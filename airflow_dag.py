import logging
import sys
from datetime import timedelta
from pathlib import Path

import pendulum
from airflow.sdk import dag, task

PROJECT_DIR = Path(__file__).resolve().parent
if str(PROJECT_DIR) not in sys.path:
    sys.path.insert(0, str(PROJECT_DIR))

from src import cleaner, config, loader, scraper

logger = logging.getLogger("kaspi_pipeline")

default_args = {
    "owner": "kaspi_team",
    "retries": 2,
    "retry_delay": timedelta(minutes=5),
    "execution_timeout": timedelta(minutes=30),
}


@dag(
    dag_id="kaspi_smartphones_pipeline",
    description="Kaspi.kz smartphones: scraping -> cleaning -> loading into SQLite",
    schedule="30 9 * * *",
    start_date=pendulum.datetime(2026, 11, 1, tz="Asia/Almaty"),
    catchup=False,
    max_active_runs=1,
    default_args=default_args,
    tags=["kaspi", "scraping", "final_project"],
)
def kaspi_smartphones_pipeline():
    @task
    def scrape_kaspi():
        logger.info("Step 1/4: scraping %s", config.CATEGORY_URL)
        stats = scraper.scrape()
        logger.info("Scraping finished: %s", stats)
        return stats

    @task
    def clean_data(scrape_stats):
        logger.info("Step 2/4: cleaning %s", scrape_stats["raw_path"])
        stats = cleaner.clean(scrape_stats["raw_path"], scrape_stats["scrape_date"])
        logger.info("Cleaning finished: %s", stats)
        return stats

    @task
    def load_to_sqlite(clean_stats):
        logger.info("Step 3/4: loading %s into %s", clean_stats["clean_path"], config.DB_PATH)
        stats = loader.load(clean_stats["clean_path"], clean_stats["scrape_date"])
        logger.info("Loading finished: %s", stats)
        return stats

    @task
    def check_database(load_stats):
        logger.info("Step 4/4: checking table %s", config.TABLE_NAME)
        stats = loader.check_database(load_stats["scrape_date"], load_stats["rows_in_file"])
        logger.info(
            "Pipeline finished for %s: %s rows for this date, %s rows in table",
            stats["scrape_date"], stats["rows_for_date"], stats["total_rows"],
        )
        return stats

    check_database(load_to_sqlite(clean_data(scrape_kaspi())))


kaspi_smartphones_pipeline()
