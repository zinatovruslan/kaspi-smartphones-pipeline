import argparse
import json
import logging
import sys

from playwright.sync_api import Error as PlaywrightError

from src import cleaner, config, loader, scraper

logger = logging.getLogger(__name__)


def run(max_pages):
    scrape_stats = scraper.scrape(max_pages=max_pages)
    clean_stats = cleaner.clean(scrape_stats["raw_path"], scrape_stats["scrape_date"])
    load_stats = loader.load(clean_stats["clean_path"], clean_stats["scrape_date"])
    check_stats = loader.check_database(load_stats["scrape_date"], load_stats["rows_in_file"])
    return {
        "scraped": scrape_stats["scraped"],
        "clean_records": clean_stats["clean_records"],
        "loaded": load_stats["rows_in_file"],
        "rows_for_date": check_stats["rows_for_date"],
        "total_rows": check_stats["total_rows"],
    }


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    parser = argparse.ArgumentParser(description="Run scraping, cleaning and loading without Airflow")
    parser.add_argument("--pages", type=int, default=config.MAX_PAGES)
    args = parser.parse_args()
    try:
        summary = run(args.pages)
    except (scraper.ScraperError, PlaywrightError, loader.DataQualityError) as error:
        logger.error("Pipeline failed: %s", error)
        sys.exit(1)
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
