"""
Batch Untappd audit & fix script for 2026-11-29.
Applies verified fixes from the daily beer enrichment & quality audit:
- 1 duplicate Untappd ID URL slug unified (Uchu FLASH + corrected WCB->Uchu in gemini_data)
- 2 recent 48h items corrected from 2024 to 2026 collaboration releases (Windows to VERTERE)
- 3 cross-store unlinked beers linked (Monkish Song of Silence, TEST Tickets To the Sunset, Evil Twin Make It Fruity)
- 2 newly identified unlinked beers linked (VERTERE Window To WCB 2026 Peach Sour, Craftrock Stormy Dudes Festa Beer 2026)
- 2 rolling audit master Untappd records refreshed (ISEKADO Neko Nihiki, Boerenerf Kers Kaneel Oogst 2021)
- 11 confirmed unregistered/ambiguous beers marked with updated untappd_enriched_at timestamp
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
    # 2d slug unification & Section 4/5 updates
    "https://untappd.com/b/uchu-brewing-flash-uchu-flash/6170813",
    "https://untappd.com/b/west-coast-brewing-window-to-vertere-2026-sour/7695398",
    "https://untappd.com/b/west-coast-brewing-window-to-vertere-2026-hazy/7695399",
    "https://untappd.com/b/vertere-window-to-wcb-2026-peach-sour-w-lime-and-dill/7698757",
    "https://untappd.com/b/craftrock-brewing-stormy-dudes-festa-beer-2026/7703144",
    # Rolling audit refresh
    "https://untappd.com/b/isekado-neko-nihiki/2036244",
    "https://untappd.com/b/het-boerenerf-eylenbosch-kers-kaneel-oogst-2021/4802153",
]

FIX_ITEMS = [
    # --- A. 2d Duplicate Untappd ID URL slug unification + gemini_data brewery fix (1) ---
    {
        "url": "https://beer-chouseiya.shop/shopdetail/000000001787",
        "untappd_url": "https://untappd.com/b/uchu-brewing-flash-uchu-flash/6170813",
        "gemini_update": {
            "brewery_name_en": "Uchu Brewing",
            "brewery_name_jp": "うちゅうブルーイング",
            "beer_name_en": "宇宙FLASH（UCHU FLASH）",
            "beer_name_jp": "宇宙FLASH",
            "beer_name_core": "宇宙FLASH",
            "product_type": "beer",
            "is_set": False,
        },
    },
    # --- B. Recent 48h items fixed from 2024 -> 2026 batch (2) ---
    {
        "url": "https://beer-chouseiya.shop/shopdetail/000000003366",
        "untappd_url": "https://untappd.com/b/west-coast-brewing-window-to-vertere-2026-sour/7695398",
        "gemini_update": {
            "brewery_name_en": "West Coast Brewing",
            "brewery_name_jp": "ウエストコーストブルーイング",
            "beer_name_en": "Window to VERTERE 2026 (Sour)",
            "beer_name_jp": "Windows to VERTERE (Plum Sour)",
            "beer_name_core": "Window to VERTERE 2026 (Sour)",
            "product_type": "beer",
            "is_set": False,
        },
    },
    {
        "url": "https://beer-chouseiya.shop/shopdetail/000000002078",
        "untappd_url": "https://untappd.com/b/west-coast-brewing-window-to-vertere-2026-hazy/7695399",
        "gemini_update": {
            "brewery_name_en": "West Coast Brewing",
            "brewery_name_jp": "ウエストコーストブルーイング",
            "beer_name_en": "Window to VERTERE 2026 (Hazy)",
            "beer_name_jp": "Windows to VERTERE (Hazy Double IPA)",
            "beer_name_core": "Window to VERTERE 2026 (Hazy)",
            "product_type": "beer",
            "is_set": False,
        },
    },
    # --- C. Cross-store linkable beers (3) ---
    {
        "url": "https://maruho.shop/products/song-of-silence-473ml-monkish",
        "untappd_url": "https://untappd.com/b/monkish-brewing-co-song-of-silence/4729271",
        "gemini_update": {
            "brewery_name_en": "Monkish Brewing Co.",
            "brewery_name_jp": "モンキッシュ",
            "beer_name_en": "Song of Silence",
            "beer_name_core": "Song of Silence",
            "product_type": "beer",
            "is_set": False,
        },
    },
    {
        "url": "https://maruho.shop/products/tickets-to-the-sunset-collab-w-test-473ml-eviltwin",
        "untappd_url": "https://untappd.com/b/test-tickets-to-the-sunset/6921498",
        "gemini_update": {
            "brewery_name_en": "TEST",
            "brewery_name_jp": "テスト",
            "beer_name_en": "Tickets To the Sunset",
            "beer_name_core": "Tickets To the Sunset",
            "product_type": "beer",
            "is_set": False,
        },
    },
    {
        "url": "https://maruho.shop/products/make-it-fruity-red-grape-hawthorn-pomegranate-473ml-eviltwin",
        "untappd_url": "https://untappd.com/b/evil-twin-brewing-nyc-make-it-fruity-red-grape-hawthorn-pomegranate/6852808",
        "gemini_update": {
            "brewery_name_en": "Evil Twin Brewing NYC",
            "brewery_name_jp": "イーヴルツイン",
            "beer_name_en": "MAKE IT FRUITY RED GRAPE, HAWTHORN, POMEGRANATE",
            "beer_name_core": "MAKE IT FRUITY RED GRAPE, HAWTHORN, POMEGRANATE",
            "product_type": "beer",
            "is_set": False,
        },
    },
    # --- D. Newly identified unlinked beers (2) ---
    {
        "url": "https://beer-chouseiya.shop/shopdetail/000000001440",
        "untappd_url": "https://untappd.com/b/vertere-window-to-wcb-2026-peach-sour-w-lime-and-dill/7698757",
        "gemini_update": {
            "brewery_name_en": "VERTERE",
            "brewery_name_jp": "バテレ",
            "beer_name_en": "Window To WCB 2026 Peach Sour W/Lime & Dill",
            "beer_name_jp": "Windows to WCB (Peach Sour)",
            "beer_name_core": "Window To WCB 2026 Peach Sour W/Lime & Dill",
            "product_type": "beer",
            "is_set": False,
        },
    },
    {
        "url": "https://beer-chouseiya.shop/shopdetail/000000001311",
        "untappd_url": "https://untappd.com/b/craftrock-brewing-stormy-dudes-festa-beer-2026/7703144",
        "gemini_update": {
            "brewery_name_en": "Craftrock Brewing",
            "brewery_name_jp": "クラフトロック",
            "beer_name_en": "Stormy Dudes Festa Beer 2026",
            "beer_name_jp": "STORMY DUDES FESTA 2026",
            "beer_name_core": "Stormy Dudes Festa Beer 2026",
            "product_type": "beer",
            "is_set": False,
        },
    },
]

# Confirmed unregistered or ambiguous (cannot determine hop/batch safely) -> touch untappd_enriched_at
INVESTIGATED_HOLD_URLS = [
    "https://beervolta.com/?pid=173884556",
    "https://beer-chouseiya.shop/shopdetail/000000000108",
    "https://beer-chouseiya.shop/shopdetail/000000002921",
    "https://witchcraftmarket.com/products/trinity-blaster-pale-ale",
    "https://witchcraftmarket.com/products/buchikamashi-helles",
    "https://www.arome.jp/products/detail.php?product_id=8431",
    "https://beer-chouseiya.shop/shopdetail/000000001597",
    "https://beer-chouseiya.shop/shopdetail/000000003451",
    "https://beer-chouseiya.shop/shopdetail/000000003468",
    "https://beer-chouseiya.shop/shopdetail/000000000860",
    "https://beer-chouseiya.shop/shopdetail/000000003442",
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
        gem_update["url"] = url
        gem_update["untappd_url"] = untappd_url
        gem_update["updated_at"] = now_iso

        run_db_op(lambda g=gem_update: sync_execute(sb.table("gemini_data").upsert(g, on_conflict="url")))
        run_db_op(
            lambda u=url, uu=untappd_url: sync_execute(
                sb.table("scraped_beers")
                .update({"untappd_url": uu, "untappd_enriched_at": now_iso})
                .eq("url", u)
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
