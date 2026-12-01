"""
Batch Untappd audit & fix script for 2026-12-02.
Applies verified updates from the daily beer enrichment & quality audit:
- Section 1 (Unenriched): 0 items
- Section 2 (Auto-detected anomalies): 0 items
- Section 3 (Cross-store lateral expansion): 1 item
  * Linked 151l Diamondback Locust Point (https://151l.shop/?pid=194973357)
    to Diamondback Brewing Co. Locust Point Lager (3464488)
- Section 4 (Recent 48h visual verification): 30 items checked, 0 anomalies found
- Section 5 (Unlinked beers investigation): 12 items
  * 1 linked via Section 3 (Diamondback Locust Point)
  * 11 confirmed unregistered / hop-unspecified hold -> updated untappd_enriched_at
- Section 6 (Rolling audit): 3 unique Untappd URLs covering 5 items
  * Refreshed master Untappd records in untappd_data
- Refreshed beer_info_view materialized view
"""
import asyncio
import logging
import time
from datetime import datetime, timezone

from backend.src.core.db import get_supabase_client, refresh_materialized_view, sync_execute
from backend.src.core.utils import map_details_to_payload
from backend.src.services.untappd.http_client import close_async_client, scrape_beer_details

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

UNTAPPD_SCRAPE_URLS = [
    # Section 3 / 5 newly linked item
    "https://untappd.com/b/diamondback-brewing-co-locust-point-lager/3464488",
    # Section 6 rolling audit refresh (3 unique URLs covering 5 items)
    "https://untappd.com/b/sante-adairius-rustic-ales-portraits-carignon/6266017",
    "https://untappd.com/b/uchu-brewing-sun/6031002",
    "https://untappd.com/b/minoh-beer-minoh-pilsner/47240",
]

FIX_ITEMS = [
    # Section 3 / 5 lateral expansion
    {
        "url": "https://151l.shop/?pid=194973357",
        "untappd_url": "https://untappd.com/b/diamondback-brewing-co-locust-point-lager/3464488",
        "gemini_update": {
            "brewery_name_en": "Diamondback Brewing Co.",
            "brewery_name_jp": "ダイアモンドバック",
        },
    },
]

# Confirmed unregistered or ambiguous (cannot determine hop/variant safely) -> touch untappd_enriched_at
INVESTIGATED_HOLD_URLS = [
    "https://beer-chouseiya.shop/shopdetail/000000003468",   # 丹波路ブルワリー バーレイワイン8 (unregistered)
    "https://beervolta.com/?pid=173884556",                  # Side Project Single Farm (hop variant unspecified)
    "https://beer-chouseiya.shop/shopdetail/000000000860",   # Kankiku 豊穣日和'26-ラガー編- (unregistered)
    "https://witchcraftmarket.com/products/buchikamashi-helles",       # GAME BREW アラケス (unregistered)
    "https://beer-chouseiya.shop/shopdetail/000000003442",   # Kankiku 豊穣日和'26-セゾン編- (unregistered)
    "https://beer-chouseiya.shop/shopdetail/000000000108",   # 大山Gビール インペリアルスタウト 2025 (unregistered)
    "https://beer-chouseiya.shop/shopdetail/000000002921",   # 大山Gビール 八郷 秋あがり (unregistered / vintage unspecified)
    "https://beer-chouseiya.shop/shopdetail/000000003451",   # REC CIDER BEER WORKS アップルバース (unregistered)
    "https://beer-chouseiya.shop/shopdetail/000000001597",   # 伊勢角屋麦酒 Kadoya Nouveau 2026 (unregistered)
    "https://witchcraftmarket.com/products/trinity-blaster-pale-ale",  # GAME BREW ビューネイ (unregistered)
    "https://www.arome.jp/products/detail.php?product_id=8431",        # 伊勢角屋麦酒 カドヤ・ヌーヴォー 2026 (unregistered)
]


def run_db_op(op_func, max_retries=3, delay=1.0):
    for attempt in range(max_retries):
        try:
            return op_func()
        except Exception as e:
            logger.warning(f"DB op failed (attempt {attempt + 1}/{max_retries}): {e}")
            if attempt == max_retries - 1:
                raise
            time.sleep(delay * (attempt + 1))


async def main():
    sb = get_supabase_client()
    now_iso = datetime.now(timezone.utc).isoformat()

    logger.info("[1] Scraping and upserting Untappd master details...")
    for untappd_url in UNTAPPD_SCRAPE_URLS:
        details = await scrape_beer_details(untappd_url)
        if details and details.get("untappd_beer_name"):
            payload = map_details_to_payload(details)
            payload["untappd_url"] = untappd_url
            payload["fetched_at"] = now_iso
            run_db_op(lambda p=payload: sync_execute(sb.table("untappd_data").upsert(p, on_conflict="untappd_url")))
            logger.info(f"  Upserted: [{details.get('untappd_brewery_name')}] {details.get('untappd_beer_name')}")
        else:
            logger.warning(f"  Failed to scrape details for {untappd_url}")
        await asyncio.sleep(0.4)

    await close_async_client()

    logger.info(f"[2] Updating {len(FIX_ITEMS)} linked items in gemini_data and scraped_beers...")
    for item in FIX_ITEMS:
        url = item["url"]
        untappd_url = item["untappd_url"]
        gem_update = dict(item["gemini_update"])
        gem_update["untappd_url"] = untappd_url
        gem_update["updated_at"] = now_iso

        run_db_op(lambda u=url, g=gem_update: sync_execute(sb.table("gemini_data").update(g).eq("url", u)))
        run_db_op(
            lambda u=url, uu=untappd_url: sync_execute(
                sb.table("scraped_beers")
                .update({"untappd_url": uu, "untappd_enriched_at": now_iso})
                .eq("url", u)
            )
        )
        run_db_op(
            lambda u=url: sync_execute(
                sb.table("untappd_search_failures")
                .update({"resolved": True})
                .eq("product_url", u)
                .eq("resolved", False)
            )
        )
        logger.info(f"  Updated {url} -> {untappd_url}")

    logger.info(f"[3] Recording investigation timestamp on {len(INVESTIGATED_HOLD_URLS)} hold/unregistered beers...")
    for url in INVESTIGATED_HOLD_URLS:
        run_db_op(
            lambda u=url: sync_execute(
                sb.table("scraped_beers")
                .update({"untappd_enriched_at": now_iso})
                .eq("url", u)
            )
        )
        logger.info(f"  Marked investigated: {url}")

    logger.info("[4] Refreshing Materialized View (beer_info_view)...")
    run_db_op(lambda: refresh_materialized_view(sb, logger))
    logger.info("Done!")


if __name__ == "__main__":
    asyncio.run(main())
