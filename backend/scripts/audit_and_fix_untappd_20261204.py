"""
Batch Untappd audit & fix script for 2026-12-04.
Applies verified updates from the daily beer enrichment & quality audit:
- Section 1 (Unenriched): 0 items
- Section 2 (Auto-detected anomalies): 0 items
- Section 3 (Cross-store lateral expansion): 0 items
- Section 4 (Recent 48h-72h visual verification):
  * Fixed mislinked BEER VOLTA Shiga Kogen B3 Miyama #004:
    red #004 (4156324) -> B3 Miyama (Baby Blonde Brett Miyama) #004 (7671343)
  * Filled missing brewery_name_jp in gemini_data for 3 Arome items (Uchu, Migration)
- Section 5 (Unlinked beers investigation): 18 items
  * Linked 7 items:
    - (Arome) GMT+9 x 3 Sons / Spiced Solstice -> WCB GMT+9 / Spiced Solstice (7709142)
    - (Arome) GMT+9 x 3 Sons / Winter Eclipse -> WCB GMT+9 / Winter Eclipse (7709144)
    - (Chouseiya) 木樽熟成山伏 blueberry red (500ml缶) -> Barrel Aged Yama-Bushi Blueberry Red (7628560)
    - (Chouseiya) 木樽熟成山伏 red (500ml缶) -> Barrel Aged Yama-Bushi red #010 (6961963)
    - (BEER VOLTA) Field Ales: Migiashi -> Right Foot (みぎあし) (7709266)
    - (BEER VOLTA) Field Ales: Hidariashi -> Left Foot (ひだりあし) (7709270)
    - (BEER VOLTA) Shiga Kogen x Taihu: Yama-Bushi Tea for Two 2 "blonde" -> (7628551)
  * 11 confirmed unregistered / ambiguous-variant holds -> updated untappd_enriched_at
- Section 6 (Rolling audit): 5 items / 5 unique Untappd URLs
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
    # Section 4 fixed mislink
    "https://untappd.com/b/tamamura-honten-co-barrel-aged-yama-bushi-b3-miyama-baby-blonde-brett-miyama-004/7671343",
    # Section 5 newly linked items
    "https://untappd.com/b/west-coast-brewing-gmt-9-spiced-solstice/7709142",
    "https://untappd.com/b/west-coast-brewing-gmt-9-winter-eclipse/7709144",
    "https://untappd.com/b/tamamura-honten-co-barrel-aged-yama-bushi-blueberry-red/7628560",
    "https://untappd.com/b/tamamura-honten-co-barrel-aged-yama-bushi-red-010/6961963",
    "https://untappd.com/b/field-ales-right-foot/7709266",
    "https://untappd.com/b/field-ales-left-foot/7709270",
    "https://untappd.com/b/tamamura-honten-co-barrel-aged-yama-bushi-tea-for-two-2-blonde/7628551",
    # Section 6 rolling audit refresh (5 items / 5 unique URLs)
    "https://untappd.com/b/minamishinshu-beer-cask-stout/4508078",
    "https://untappd.com/b/ikspiari-co-harvestmoon-pilsner/56440",
    "https://untappd.com/b/tamamura-honten-co-shiga-kogen-pale-ale/55706",
    "https://untappd.com/b/tamamura-honten-co-shiga-kogen-indian-summer-saison/57366",
    "https://untappd.com/b/smog-city-brewing-co-smog-czech/6198147",
]

FIX_ITEMS = [
    # Section 4 mislink fix (72h review)
    {
        "url": "https://beervolta.com/?pid=195028040",
        "untappd_url": "https://untappd.com/b/tamamura-honten-co-barrel-aged-yama-bushi-b3-miyama-baby-blonde-brett-miyama-004/7671343",
        "gemini_update": {},
    },
    # Section 5 newly linked items
    {
        "url": "https://www.arome.jp/products/detail.php?product_id=8491",
        "untappd_url": "https://untappd.com/b/west-coast-brewing-gmt-9-spiced-solstice/7709142",
        "gemini_update": {
            "brewery_name_en": "West Coast Brewing x 3 Sons Brewing Co.",
            "brewery_name_jp": "ウエストコーストブルーイング x スリーサンズ",
        },
    },
    {
        "url": "https://www.arome.jp/products/detail.php?product_id=8490",
        "untappd_url": "https://untappd.com/b/west-coast-brewing-gmt-9-winter-eclipse/7709144",
        "gemini_update": {
            "brewery_name_en": "West Coast Brewing x 3 Sons Brewing Co.",
            "brewery_name_jp": "ウエストコーストブルーイング x スリーサンズ",
        },
    },
    {
        "url": "https://beer-chouseiya.shop/shopdetail/000000003476",
        "untappd_url": "https://untappd.com/b/tamamura-honten-co-barrel-aged-yama-bushi-blueberry-red/7628560",
        "gemini_update": {},
    },
    {
        "url": "https://beer-chouseiya.shop/shopdetail/000000003475",
        "untappd_url": "https://untappd.com/b/tamamura-honten-co-barrel-aged-yama-bushi-red-010/6961963",
        "gemini_update": {},
    },
    {
        "url": "https://beervolta.com/?pid=195045937",
        "untappd_url": "https://untappd.com/b/field-ales-right-foot/7709266",
        "gemini_update": {
            "brewery_name_en": "Field Ales",
            "brewery_name_jp": "フィールドエールズ",
        },
    },
    {
        "url": "https://beervolta.com/?pid=195045935",
        "untappd_url": "https://untappd.com/b/field-ales-left-foot/7709270",
        "gemini_update": {
            "brewery_name_en": "Field Ales",
            "brewery_name_jp": "フィールドエールズ",
        },
    },
    {
        "url": "https://beervolta.com/?pid=195028043",
        "untappd_url": "https://untappd.com/b/tamamura-honten-co-barrel-aged-yama-bushi-tea-for-two-2-blonde/7628551",
        "gemini_update": {
            "brewery_name_en": "Tamamura Honten Co.",
            "brewery_name_jp": "志賀高原ビール",
        },
    },
]

# Section 4 metadata cleanup (Untappd link already accurate, fill missing brewery_name_jp in gemini_data)
GEMINI_METADATA_UPDATES = [
    {
        "url": "https://www.arome.jp/products/detail.php?product_id=5116",
        "update": {
            "brewery_name_jp": "うちゅうブルーイング",
        },
    },
    {
        "url": "https://www.arome.jp/products/detail.php?product_id=2371",
        "update": {
            "brewery_name_jp": "マイグレーションブルーイング",
        },
    },
    {
        "url": "https://www.arome.jp/products/detail.php?product_id=6661",
        "update": {
            "brewery_name_jp": "マイグレーションブルーイング",
        },
    },
]

# Confirmed unregistered or ambiguous (cannot determine hop/vintage safely) -> touch untappd_enriched_at
INVESTIGATED_HOLD_URLS = [
    "https://beer-chouseiya.shop/shopdetail/000000000108",             # 大山Gビール インペリアルスタウト 2025 (unregistered)
    "https://beer-chouseiya.shop/shopdetail/000000003468",             # 丹波路ブルワリー バーレイワイン8 (unregistered)
    "https://beervolta.com/?pid=173884556",                            # Side Project Single Farm (hop variant unspecified)
    "https://beer-chouseiya.shop/shopdetail/000000000860",             # Kankiku 豊穣日和'26-ラガー編- (unregistered)
    "https://witchcraftmarket.com/products/trinity-blaster-pale-ale",  # GAME BREW ビューネイ (unregistered)
    "https://witchcraftmarket.com/products/buchikamashi-helles",       # GAME BREW アラケス (unregistered)
    "https://beer-chouseiya.shop/shopdetail/000000003442",             # Kankiku 豊穣日和'26-セゾン編- (unregistered)
    "https://beer-chouseiya.shop/shopdetail/000000002921",             # 大山Gビール 八郷 秋あがり (vintage unspecified / unregistered)
    "https://beer-chouseiya.shop/shopdetail/000000003451",             # REC CIDER BEER WORKS アップルバース (unregistered)
    "https://beer-chouseiya.shop/shopdetail/000000001597",             # 伊勢角屋麦酒 Kadoya Nouveau 2026 (unregistered)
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
