"""
Batch Untappd audit & fix script for 2026-12-01.
Applies verified fixes from the daily beer enrichment & quality audit:
- Section 3: Rejected 3 false-positive Mango lateral-expansion candidates for Raspberry/Peach/Lemon Boston Tea Party
- Section 4 (2 items):
  * Fixed Night Shift HOOT Hard Seltzer: Lemon Lime from Lime Seltzer (3285317) to Hoot Lemon Lime (4373763)
  * Normalized Night Shift HOOT Hard Seltzer: Strawberry Kiwi to canonical URL (4373758)
- Section 5 (6 linked, 11 hold/unregistered):
  * Linked 6 Antenna America beers (Night Shift Hoot Blood Orange Mango, Boston Tea Party Raspberry/Lemon/Peach, Nite Lite, Diamondback DDH Hop Broth)
  * Marked 11 unregistered/ambiguous beers with updated untappd_enriched_at timestamp
- Section 6 (4 unique Untappd URLs across 5 items):
  * Refreshed rolling audit master Untappd records in untappd_data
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
    # Section 4 fixes
    "https://untappd.com/b/night-shift-brewing-hoot-lemon-lime/4373763",
    "https://untappd.com/b/night-shift-brewing-hoot-strawberry-kiwi/4373758",
    # Section 5 newly linked items
    "https://untappd.com/b/night-shift-brewing-hoot-blood-orange-mango/3767034",
    "https://untappd.com/b/diamondback-brewing-co-double-dry-hopped-hop-broth/2135303",
    "https://untappd.com/b/night-shift-brewing-boston-tea-party-raspberry/6695853",
    "https://untappd.com/b/night-shift-brewing-boston-tea-party-lemon/6695857",
    "https://untappd.com/b/night-shift-brewing-boston-tea-party-peach/6702855",
    "https://untappd.com/b/night-shift-brewing-nite-lite/1674549",
    # Section 6 rolling audit refresh (4 unique URLs covering 5 items)
    "https://untappd.com/b/wormtown-brewery-be-hoppy/6929",
    "https://untappd.com/b/minoh-beer-minoh-oyamada-berries-delaware-ver-ver/2927784",
    "https://untappd.com/b/minoh-beer-minoh-weizen/88214",
    "https://untappd.com/b/minoh-beer-minoh-stout/22927",
]

FIX_ITEMS = [
    # Section 4 fixes
    {
        "url": "https://www.antenna-america.com/products/r132-c12008",
        "untappd_url": "https://untappd.com/b/night-shift-brewing-hoot-lemon-lime/4373763",
        "gemini_update": {},
    },
    {
        "url": "https://www.antenna-america.com/products/r132-c12006",
        "untappd_url": "https://untappd.com/b/night-shift-brewing-hoot-strawberry-kiwi/4373758",
        "gemini_update": {},
    },
    # Section 5 newly linked items
    {
        "url": "https://www.antenna-america.com/products/r132-c12007",
        "untappd_url": "https://untappd.com/b/night-shift-brewing-hoot-blood-orange-mango/3767034",
        "gemini_update": {},
    },
    {
        "url": "https://www.antenna-america.com/products/b138-c12003",
        "untappd_url": "https://untappd.com/b/diamondback-brewing-co-double-dry-hopped-hop-broth/2135303",
        "gemini_update": {
            "brewery_name_en": "Diamondback Brewing Co.",
            "brewery_name_jp": "ダイアモンドバック",
        },
    },
    {
        "url": "https://www.antenna-america.com/products/r132-c12001",
        "untappd_url": "https://untappd.com/b/night-shift-brewing-boston-tea-party-raspberry/6695853",
        "gemini_update": {},
    },
    {
        "url": "https://www.antenna-america.com/products/r132-c12004",
        "untappd_url": "https://untappd.com/b/night-shift-brewing-boston-tea-party-lemon/6695857",
        "gemini_update": {},
    },
    {
        "url": "https://www.antenna-america.com/products/r132-c12002",
        "untappd_url": "https://untappd.com/b/night-shift-brewing-boston-tea-party-peach/6702855",
        "gemini_update": {},
    },
    {
        "url": "https://www.antenna-america.com/products/b132-c16008",
        "untappd_url": "https://untappd.com/b/night-shift-brewing-nite-lite/1674549",
        "gemini_update": {},
    },
]

# Confirmed unregistered or ambiguous (cannot determine hop/batch safely) -> touch untappd_enriched_at
INVESTIGATED_HOLD_URLS = [
    "https://beervolta.com/?pid=173884556",                  # Side Project Single Farm (hop variant unspecified)
    "https://beer-chouseiya.shop/shopdetail/000000003468",   # 丹波路ブルワリー バーレイワイン8 (unregistered)
    "https://beer-chouseiya.shop/shopdetail/000000000860",   # Kankiku 豊穣日和'26-ラガー編- (unregistered)
    "https://beer-chouseiya.shop/shopdetail/000000003442",   # Kankiku 豊穣日和'26-セゾン編- (unregistered)
    "https://beer-chouseiya.shop/shopdetail/000000000108",   # 大山Gビール インペリアルスタウト 2025 (unregistered)
    "https://beer-chouseiya.shop/shopdetail/000000002921",   # 大山Gビール 八郷 秋あがり (unregistered)
    "https://witchcraftmarket.com/products/trinity-blaster-pale-ale",  # GAME BREW ビューネイ (unregistered)
    "https://www.arome.jp/products/detail.php?product_id=8431",        # 伊勢角屋麦酒 カドヤ・ヌーヴォー 2026 (unregistered)
    "https://witchcraftmarket.com/products/buchikamashi-helles",       # GAME BREW アラケス (unregistered)
    "https://beer-chouseiya.shop/shopdetail/000000001597",   # 伊勢角屋麦酒 Kadoya Nouveau 2026 (unregistered)
    "https://beer-chouseiya.shop/shopdetail/000000003451",   # REC CIDER BEER WORKS アップルバース (unregistered)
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
