import json
import os
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
RAW_DIR = DATA_DIR / "raw"
CLEAN_DIR = DATA_DIR / "clean"
STATS_DIR = DATA_DIR / "stats"
DB_PATH = Path(os.getenv("DB_PATH", DATA_DIR / "output.db"))
SCHEMA_PATH = BASE_DIR / "sql" / "create_table.sql"

CATEGORY_URL = os.getenv("KASPI_URL", "https://kaspi.kz/shop/c/smartphones/")
CITY_CODE = os.getenv("KASPI_CITY_CODE", "750000000")
CITY_NAME = os.getenv("KASPI_CITY_NAME", "Almaty")
MAX_PAGES = int(os.getenv("MAX_PAGES", "20"))
MIN_RECORDS = 200
PAGE_TIMEOUT_MS = 30000
PAGE_LOAD_ATTEMPTS = 3
PAGE_DELAY_SECONDS = float(os.getenv("PAGE_DELAY_SECONDS", "10"))
HEADLESS = os.getenv("HEADLESS", "true").lower() == "true"
BROWSER_PATH = os.getenv("BROWSER_PATH") or None
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36"
)
TIMEZONE = ZoneInfo("Asia/Almaty")
TABLE_NAME = "smartphones"


def now():
    return datetime.now(TIMEZONE)


def today():
    return now().date().isoformat()


def ensure_dirs():
    for folder in (RAW_DIR, CLEAN_DIR, STATS_DIR, DB_PATH.parent):
        folder.mkdir(parents=True, exist_ok=True)


def raw_path(scrape_date):
    return RAW_DIR / f"kaspi_smartphones_{scrape_date}.json"


def clean_path(scrape_date):
    return CLEAN_DIR / f"kaspi_smartphones_{scrape_date}.csv"


def save_stats(stage, stats):
    ensure_dirs()
    path = STATS_DIR / f"{stage}.json"
    with open(path, "w", encoding="utf-8") as file:
        json.dump(stats, file, indent=2, ensure_ascii=False, default=str)
    return path


def load_stats(stage):
    path = STATS_DIR / f"{stage}.json"
    if not path.exists():
        return None
    with open(path, encoding="utf-8") as file:
        return json.load(file)
