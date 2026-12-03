import logging
import re
from typing import List, Dict, Any, Optional, Set
from datetime import datetime, timezone, timedelta

logger = logging.getLogger(__name__)


def extract_untappd_beer_id(untappd_url: Optional[str]) -> Optional[str]:
    """Extract numeric Untappd beer ID from the end of a beer URL."""
    if not untappd_url:
        return None
    m = re.search(r'/(\d+)/?$', untappd_url.strip())
    return m.group(1) if m else None


def resolve_canonical_untappd_urls(supabase: Any, untappd_urls: List[str]) -> Dict[str, str]:
    """
    Resolve incoming Untappd beer URLs to existing canonical URLs in `untappd_data`
    sharing the same numeric beer ID (e.g. unifying slug variants like
    `/b/monkish-brewing-co-shinjuku/7695580` -> `/b/monkish-brewing-co-monkish-shinjuku/7695580`).
    Returns a mapping `{original_url: canonical_url}` for URLs that differ.
    """
    if not supabase or not untappd_urls:
        return {}

    id_to_inputs: Dict[str, Set[str]] = {}
    for u in untappd_urls:
        bid = extract_untappd_beer_id(u)
        if bid:
            id_to_inputs.setdefault(bid, set()).add(u)

    if not id_to_inputs:
        return {}

    remap: Dict[str, str] = {}
    for bid, input_urls in id_to_inputs.items():
        try:
            res = supabase.table('untappd_data').select('untappd_url').ilike('untappd_url', f'%/{bid}').limit(5).execute()
            existing = [r['untappd_url'] for r in (res.data or []) if extract_untappd_beer_id(r.get('untappd_url')) == bid]
            if existing:
                # Prefer an already-stored URL (stable canonical URL)
                canonical = sorted(existing)[0]
            else:
                # Multiple slug variants within the same batch: pick deterministic canonical
                canonical = sorted(input_urls)[0]

            for u in input_urls:
                if u != canonical:
                    remap[u] = canonical
        except Exception as e:
            logger.warning(f"  ⚠️ Failed to resolve canonical Untappd URL for ID {bid}: {e}")

    return remap

def fetch_beers(
    supabase: Any,
    mode: str,
    offset: int,
    db_fetch_limit: int,
    shop_filter: Optional[str] = None,
    name_filter: Optional[str] = None,
    skip_urls_for_backoff: Optional[Set[str]] = None,
    force: bool = False,
    source: str = 'auto',
) -> List[Dict[str, Any]]:
    """Fetches candidates based on current mode."""
    if mode == 'missing':
        if source in ('auto', 'fresh'):
            # 1. Prioritize fresh un-enriched items directly from scraped_beers (so items not yet in beer_info_view are processed)
            sb_query = supabase.table('scraped_beers') \
                .select('url, name, shop, untappd_url, first_seen, stock_status') \
                .neq('stock_status', 'Dead Link') \
                .is_('untappd_enriched_at', 'null')
            if shop_filter:
                sb_query = sb_query.eq('shop', shop_filter)
            if name_filter:
                sb_query = sb_query.ilike('name', f'%{name_filter}%')
            sb_res = sb_query.order('stock_status', desc=False).order('first_seen', desc=True).limit(db_fetch_limit).offset(offset).execute()
            fresh_beers = sb_res.data or []

            if fresh_beers:
                fresh_urls = [b['url'] for b in fresh_beers if b.get('url')]
                g_map: Dict[str, Any] = {}
                if fresh_urls:
                    try:
                        g_res = supabase.table('gemini_data') \
                            .select('url, beer_name_en, beer_name_jp, brewery_name_en, brewery_name_jp, product_type') \
                            .in_('url', fresh_urls).execute()
                        g_map = {r['url']: r for r in (g_res.data or [])}
                    except Exception as e:
                        logger.warning(f"  ⚠️ Error fetching gemini_data for fresh beers: {e}")
                for b in fresh_beers:
                    g_info = g_map.get(b['url'], {})
                    b.update({
                        'beer_name_en': g_info.get('beer_name_en'),
                        'beer_name_jp': g_info.get('beer_name_jp'),
                        'brewery_name_en': g_info.get('brewery_name_en'),
                        'brewery_name_jp': g_info.get('brewery_name_jp'),
                        'product_type': g_info.get('product_type', 'beer'),
                    })
                if skip_urls_for_backoff:
                    fresh_beers = [b for b in fresh_beers if b.get('url') not in skip_urls_for_backoff]
                return fresh_beers
            if source == 'fresh':
                return []

        # 2. Second priority: Items in view that still lack untappd_url or details
        query: Any = supabase.table('beer_info_view') \
            .select('url, name, shop, beer_name_en, beer_name_jp, brewery_name_en, brewery_name_jp, product_type, untappd_url, untappd_beer_name, untappd_brewery_name') \
            .or_('untappd_url.is.null,untappd_url.ilike.%/search?%,untappd_beer_name.is.null') \
            .or_('product_type.eq.beer,product_type.is.null')
        if shop_filter:
            query = query.eq('shop', shop_filter)
        if name_filter:
            query = query.ilike('name', f'%{name_filter}%')
        res: Any = query.order('stock_status', desc=False).order('first_seen', desc=True).limit(db_fetch_limit).offset(offset).execute()
        beers = res.data or []
        
        if skip_urls_for_backoff:
            beers = [b for b in beers if b.get('url') not in skip_urls_for_backoff]
        return beers

    elif mode == 'refresh':
        logger.info(f"\n📂 Loading batch of REFRESH beers (offset={offset})...")

        def _dedupe_by_untappd_url(items: List[Dict[str, Any]], seen: Set[str]) -> List[Dict[str, Any]]:
            deduped: List[Dict[str, Any]] = []
            for item in items:
                u_url = item.get('untappd_url')
                if u_url:
                    if u_url in seen:
                        continue
                    seen.add(u_url)
                deduped.append(item)
            return deduped

        seen_untappd_urls: Set[str] = set()
        results: List[Dict[str, Any]] = []

        # Priority 1: In-stock beers whose Untappd rating is still NULL (N/A, <10 ratings on Untappd)
        # Refresh every 2 days (capped at half the batch so regular beers are never starved)
        if not (name_filter or force) and offset == 0:
            cutoff_na: str = (datetime.now(timezone.utc) - timedelta(days=2)).isoformat()
            na_query = supabase.table('beer_info_view') \
                .select('url, name, untappd_url, stock_status, untappd_fetched_at, untappd_rating') \
                .not_.is_('untappd_url', 'null') \
                .neq('stock_status', 'Sold Out') \
                .is_('untappd_rating', 'null') \
                .or_(f'untappd_fetched_at.is.null,untappd_fetched_at.lt.{cutoff_na}')
            if shop_filter:
                na_query = na_query.eq('shop', shop_filter)
            na_res = na_query.order('untappd_fetched_at', desc=False, nullsfirst=True).limit(db_fetch_limit).execute()
            na_cap: int = max(1, db_fetch_limit // 2)
            na_beers = _dedupe_by_untappd_url(na_res.data or [], seen_untappd_urls)[:na_cap]
            # Keep only actually selected untappd_urls in seen_untappd_urls
            seen_untappd_urls = {b['untappd_url'] for b in na_beers if b.get('untappd_url')}
            if na_beers:
                logger.info(f"  🎯 Prioritizing {len(na_beers)} N/A-rating beers (fetched >2d ago)")
            results.extend(na_beers)

        # Priority 2: Standard stale beers (5+ days since last fetch or missing beer_name)
        remaining_slots: int = db_fetch_limit - len(results)
        if remaining_slots > 0:
            query = supabase.table('beer_info_view') \
                .select('url, name, untappd_url, stock_status, untappd_fetched_at, untappd_rating') \
                .not_.is_('untappd_url', 'null') \
                .neq('stock_status', 'Sold Out')
            if not (name_filter or force):
                cutoff_date: str = (datetime.now(timezone.utc) - timedelta(days=5)).isoformat()
                query = query.or_(f'untappd_fetched_at.is.null,untappd_fetched_at.lt.{cutoff_date},untappd_beer_name.is.null')
            if shop_filter:
                query = query.eq('shop', shop_filter)
            if name_filter:
                query = query.ilike('name', f'%{name_filter}%')
            res = query.order('untappd_fetched_at', desc=False, nullsfirst=True).limit(db_fetch_limit).offset(offset).execute()
            std_beers = _dedupe_by_untappd_url(res.data or [], seen_untappd_urls)[:remaining_slots]
            results.extend(std_beers)

        return results

    elif mode == 'retry-failures':
        logger.info(f"\n📂 Loading unresolved failures from untappd_search_failures (offset={offset})...")
        query = supabase.table('untappd_search_failures') \
            .select('product_url, failure_reason, beer_name, brewery_name') \
            .eq('resolved', False)
        if name_filter:
            query = query.ilike('beer_name', f'%{name_filter}%')
        res = query.order('last_failed_at', desc=False).limit(db_fetch_limit).offset(offset).execute()
        urls = [f['product_url'] for f in (res.data or []) if f.get('product_url')]
        if not urls:
            return []
        b_query = supabase.table('beer_info_view').select(
            'url, name, shop, beer_name_en, beer_name_jp, brewery_name_en, brewery_name_jp, product_type, untappd_url, untappd_beer_name, untappd_brewery_name'
        ).in_('url', urls)
        if shop_filter:
            b_query = b_query.eq('shop', shop_filter)
        b_res = b_query.execute()
        beer_map = {b['url']: b for b in (b_res.data or [])}
        beers = []
        for f in (res.data or []):
            b = beer_map.get(f['product_url'])
            if b:
                beers.append(b)
        return beers
    
    return []

def prefetch_gemini_untappd_urls(supabase: Any, urls: List[str]) -> Dict[str, str]:
    """Prefetch gemini_data cache to prevent N+1 queries."""
    if not urls:
        return {}
    try:
        gemini_res = supabase.table('gemini_data').select('url, untappd_url').in_('url', urls).execute()
        return {item['url']: item.get('untappd_url') for item in (gemini_res.data or []) if item.get('untappd_url')}
    except Exception as e:
        logger.warning(f"  ⚠️ Failed to prefetch gemini_data cache: {e}")
        return {}

def upsert_untappd_data(supabase: Any, untappd_payloads: List[Dict[str, Any]]) -> None:
    """Upsert to untappd_data table."""
    if untappd_payloads:
        deduped = {}
        for p in untappd_payloads:
            if p.get('untappd_url'):
                deduped[p['untappd_url']] = p
        payloads_to_save = list(deduped.values()) if deduped else untappd_payloads
        try:
            supabase.table('untappd_data').upsert(payloads_to_save).execute()
            logger.info(f"  💾 Saved {len(payloads_to_save)} items to untappd_data (Batch)")
        except Exception as e:
            logger.error(f"  ❌ Error saving to untappd_data (Batch): {e}")

def update_gemini_data_untappd_urls(supabase: Any, gemini_updates: List[Dict[str, Any]]) -> None:
    """Update untappd_url in gemini_data table, inserting a row if none exists."""
    if gemini_updates:
        success_count = 0
        now_iso = datetime.now(timezone.utc).isoformat()
        for item in gemini_updates:
            try:
                res = supabase.table('gemini_data').update({'untappd_url': item['untappd_url']}).eq('url', item['url']).execute()
                if not res.data:
                    upsert_payload: Dict[str, Any] = {
                        'url': item['url'],
                        'untappd_url': item['untappd_url'],
                        'product_type': item.get('product_type') or 'beer',
                        'is_set': False,
                        'updated_at': now_iso,
                    }
                    if item.get('brewery_name_en'):
                        upsert_payload['brewery_name_en'] = item['brewery_name_en']
                    if item.get('beer_name_en'):
                        upsert_payload['beer_name_en'] = item['beer_name_en']
                    supabase.table('gemini_data').upsert(upsert_payload).execute()
                elif res.data[0].get('product_type') is None:
                    supabase.table('gemini_data').update({'product_type': item.get('product_type') or 'beer'}).eq('url', item['url']).execute()
                success_count += 1
            except Exception as e:
                logger.error(f"  ⚠️ Error updating gemini_data for {item['url']}: {e}")
        logger.info(f"  💾 Updated {success_count} items in gemini_data (Batch)")

def update_scraped_beers_untappd_urls(supabase: Any, scraped_updates: List[Dict[str, Any]]) -> None:
    """Update untappd_url and other fields (e.g. untappd_enriched_at) in scraped_beers table."""
    if scraped_updates:
        success_count = 0
        for item in scraped_updates:
            try:
                update_fields = {k: v for k, v in item.items() if k != 'url'}
                if update_fields:
                    supabase.table('scraped_beers').update(update_fields).eq('url', item['url']).execute()
                    success_count += 1
            except Exception as e:
                logger.error(f"  ❌ Error updating scraped_beers for {item['url']}: {e}")
        logger.info(f"  💾 Linked {success_count} items in scraped_beers (Batch)")
