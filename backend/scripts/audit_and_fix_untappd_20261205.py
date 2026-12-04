"""
Batch Untappd audit & fix script for 2026-12-05.
Applies verified updates from the daily beer enrichment & quality audit:
- Section 1 (Unenriched): 0 items
- Section 2 (Auto-detected anomalies): 0 items
- Section 3 (Cross-store lateral expansion): 1 item
  * (Maruho) Force Of Nature 473ml/Obelisk -> [Obelisk Beer Co] Fresh Hop Force of Nature (6913847)
- Section 4 (Recent 48h visual verification): 30 items
  * Fixed mislinked (WITCH CRAFT MARKET) [伊勢角屋麦酒] ねこまんまIPA:
    ISEKADO IPA (55895) -> ねこまんま Rice IPA (7689915)
  * Fixed mislinked (Arome) オベリスク / フレッシュホップ・レイキング・ライト (Citra, 2026):
    Spritzy Euro Pilsner (Strata, 5971089) -> Fresh Hop Raking Light (2026) (Citra, 6914638)
  * Filled missing metadata in gemini_data for Chouseiya Alternative IPA & Maruho Fire Bird
- Section 5 (Unlinked beers investigation): 13 items
  * Linked 3 items (including 1 from Section 3):
    - (Maruho) Force Of Nature 473ml/Obelisk -> Fresh Hop Force of Nature (6913847)
    - (Maruho) Fresh Hop Raking Light 473ml/Obelisk -> Fresh Hop Raking Light (2026) (6914638)
    - (WITCH CRAFT MARKET) [GAME BREW] 魔戦士公 アラケス BUCHIKAMASHI HELLES -> ABYSS BREW - Helles (7714762)
  * 10 confirmed unregistered / ambiguous-variant holds -> updated untappd_enriched_at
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
    # Section 3 & 5 newly linked / Section 4 fixed mislinks
    "https://untappd.com/b/obelisk-beer-co-fresh-hop-force-of-nature/6913847",
    "https://untappd.com/b/obelisk-beer-co-fresh-hop-raking-light-2026/6914638",
    "https://untappd.com/b/isekado-rice-ipa/7689915",
    "https://untappd.com/b/game-brew-abyss-brew-helles/7714762",
    # Section 6 rolling audit refresh (5 items / 5 unique URLs)
    "https://untappd.com/b/vertere-galanthus/6287616",
    "https://untappd.com/b/west-coast-brewing-tdhssr-2026-first-sunrise-edition/6543297",
    "https://untappd.com/b/craftrock-brewing-alternative-ipa/3650562",
    "https://untappd.com/b/belching-beaver-brewery-peanut-butter-milk-stout/638512",
    "https://untappd.com/b/bootstrap-brewing-double-lush-puppy-juicy-ipa/5727060",
]

FIX_ITEMS = [
    # Section 3 & 5: (マルホ酒店) Force Of Nature 473ml/Obelisk
    {
        "url": "https://maruho.shop/products/force-of-nature-473ml-obelisk",
        "untappd_url": "https://untappd.com/b/obelisk-beer-co-fresh-hop-force-of-nature/6913847",
        "gemini_update": {
            "brewery_name_jp": "オベリスク",
            "beer_name_en": "Fresh Hop Force of Nature",
        },
    },
    # Section 5: (マルホ酒店) Fresh Hop Raking Light 473ml/Obelisk (Citra 2026)
    {
        "url": "https://maruho.shop/products/fresh-hop-raking-light-473ml-obelisk",
        "untappd_url": "https://untappd.com/b/obelisk-beer-co-fresh-hop-raking-light-2026/6914638",
        "gemini_update": {
            "brewery_name_jp": "オベリスク",
            "beer_name_en": "Fresh Hop Raking Light (2026)",
        },
    },
    # Section 4 fix: (WITCH CRAFT MARKET) ねこまんまIPA
    {
        "url": "https://witchcraftmarket.com/products/nekomanma-ipa",
        "untappd_url": "https://untappd.com/b/isekado-rice-ipa/7689915",
        "gemini_update": {},
    },
    # Section 4/DB fix: (アローム) Fresh Hop Raking Light (Citra 2026 vs 2024 Strata)
    {
        "url": "https://www.arome.jp/products/detail.php?product_id=8478",
        "untappd_url": "https://untappd.com/b/obelisk-beer-co-fresh-hop-raking-light-2026/6914638",
        "gemini_update": {},
    },
    # Section 5: (WITCH CRAFT MARKET) [GAME BREW] 魔戦士公 アラケス BUCHIKAMASHI HELLES
    {
        "url": "https://witchcraftmarket.com/products/buchikamashi-helles",
        "untappd_url": "https://untappd.com/b/game-brew-abyss-brew-helles/7714762",
        "gemini_update": {},
    },
]

GEMINI_METADATA_UPDATES = [
    {
        "url": "https://beer-chouseiya.shop/shopdetail/000000002572",
        "update": {
            "brewery_name_en": "Craftrock Brewing",
            "brewery_name_jp": "クラフトロック",
        },
    },
    {
        "url": "https://maruho.shop/products/fire-bird-350ml-うちゅうブルーイング",
        "update": {
            "beer_name_jp": "ファイアーバード",
        },
    },
]

# Confirmed unregistered or ambiguous (cannot determine hop/vintage safely) -> touch untappd_enriched_at
INVESTIGATED_HOLD_URLS = [
    "https://beer-chouseiya.shop/shopdetail/000000003468",             # 丹波路ブルワリー バーレイワイン8 (unregistered)
    "https://beer-chouseiya.shop/shopdetail/000000000860",             # Kankiku 豊穣日和'26-ラガー編- (unregistered)
    "https://witchcraftmarket.com/products/trinity-blaster-pale-ale",  # GAME BREW 魔龍公 ビューネイ (unregistered)
    "https://beer-chouseiya.shop/shopdetail/000000003442",             # Kankiku 豊穣日和'26-セゾン編- (unregistered)
    "https://beer-chouseiya.shop/shopdetail/000000000108",             # 大山Gビール インペリアルスタウト 2025 (unregistered)
    "https://beer-chouseiya.shop/shopdetail/000000002921",             # 大山Gビール 八郷 秋あがり (vintage unspecified / unregistered)
    "https://beervolta.com/?pid=173884556",                            # Side Project Single Farm (hop variant unspecified)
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
