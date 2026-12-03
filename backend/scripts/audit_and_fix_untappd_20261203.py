"""
Batch Untappd audit & fix script for 2026-12-03.
Applies verified updates from the daily beer enrichment & quality audit:
- Section 1 (Unenriched): 0 items
- Section 2 (Auto-detected anomalies): 0 items
- Section 3 (Cross-store lateral expansion): 0 items
- Section 4 (Recent 48h visual verification): 30 items checked, 0 Untappd link errors
  * Filled missing brewery_name_en / brewery_name_jp in gemini_data for 2 151l Diamondback items
- Section 5 (Unlinked beers investigation): 13 items
  * Linked 2 Field Ales beers (Arome):
    - ひだりあし (Hidariashi) -> Left Foot (ひだりあし) (7709270)
    - みぎあし (Migiashi) -> Right Foot (みぎあし) (7709266)
  * 11 confirmed unregistered / ambiguous-variant holds -> updated untappd_enriched_at
- Section 6 (Rolling audit): 4 unique Untappd URLs covering 5 items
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
    # Section 5 newly linked items
    "https://untappd.com/b/field-ales-left-foot/7709270",
    "https://untappd.com/b/field-ales-right-foot/7709266",
    # Section 6 rolling audit refresh (4 unique URLs covering 5 items)
    "https://untappd.com/b/song-bird-beer-moderne-wild/4647765",
    "https://untappd.com/b/tamamura-honten-co-barrel-aged-yamabushi-osmk-ore-no-sake-wo-mazeruno-ka/6500140",
    "https://untappd.com/b/harland-brewing-company-colorform/6730804",
    "https://untappd.com/b/moonraker-brewing-company-sticky-bear/5832192",
]

FIX_ITEMS = [
    # Section 5 newly linked items
    {
        "url": "https://www.arome.jp/products/detail.php?product_id=8474",
        "untappd_url": "https://untappd.com/b/field-ales-left-foot/7709270",
        "gemini_update": {
            "brewery_name_en": "Field Ales",
            "brewery_name_jp": "フィールドエールズ",
        },
    },
    {
        "url": "https://www.arome.jp/products/detail.php?product_id=8473",
        "untappd_url": "https://untappd.com/b/field-ales-right-foot/7709266",
        "gemini_update": {
            "brewery_name_en": "Field Ales",
            "brewery_name_jp": "フィールドエールズ",
        },
    },
]

# Section 4 metadata cleanup (Untappd link already accurate, fill missing brewery names in gemini_data)
GEMINI_METADATA_UPDATES = [
    {
        "url": "https://151l.shop/?pid=194973317",
        "update": {
            "brewery_name_en": "Diamondback Brewing Co.",
            "brewery_name_jp": "ダイアモンドバック",
        },
    },
    {
        "url": "https://151l.shop/?pid=194973403",
        "update": {
            "brewery_name_en": "Diamondback Brewing Co.",
            "brewery_name_jp": "ダイアモンドバック",
        },
    },
]

# Confirmed unregistered or ambiguous (cannot determine hop/vintage safely) -> touch untappd_enriched_at
INVESTIGATED_HOLD_URLS = [
    "https://witchcraftmarket.com/products/buchikamashi-helles",       # GAME BREW アラケス (unregistered)
    "https://www.arome.jp/products/detail.php?product_id=8431",        # 伊勢角屋麦酒 カドヤ・ヌーヴォー 2026 (unregistered)
    "https://witchcraftmarket.com/products/trinity-blaster-pale-ale",  # GAME BREW ビューネイ (unregistered)
    "https://beer-chouseiya.shop/shopdetail/000000001597",             # 伊勢角屋麦酒 Kadoya Nouveau 2026 (unregistered)
    "https://beer-chouseiya.shop/shopdetail/000000003451",             # REC CIDER BEER WORKS アップルバース (unregistered)
    "https://beer-chouseiya.shop/shopdetail/000000003468",             # 丹波路ブルワリー バーレイワイン8 (unregistered)
    "https://beervolta.com/?pid=173884556",                            # Side Project Single Farm (hop variant unspecified)
    "https://beer-chouseiya.shop/shopdetail/000000000860",             # Kankiku 豊穣日和'26-ラガー編- (unregistered)
    "https://beer-chouseiya.shop/shopdetail/000000003442",             # Kankiku 豊穣日和'26-セゾン編- (unregistered)
    "https://beer-chouseiya.shop/shopdetail/000000000108",             # 大山Gビール インペリアルスタウト 2025 (unregistered)
    "https://beer-chouseiya.shop/shopdetail/000000002921",             # 大山Gビール 八郷 秋あがり (vintage unspecified / unregistered)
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

    logger.info(f"[2b] Updating {len(GEMINI_METADATA_UPDATES)} gemini_data metadata records...")
    for item in GEMINI_METADATA_UPDATES:
        url = item["url"]
        upd = dict(item["update"])
        upd["updated_at"] = now_iso
        run_db_op(lambda u=url, g=upd: sync_execute(sb.table("gemini_data").update(g).eq("url", u)))
        logger.info(f"  Updated gemini_data metadata for {url}")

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
