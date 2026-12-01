import argparse
import json
import logging
import sys

import numpy as np
import pandas as pd

from src import config

logger = logging.getLogger(__name__)

MEMORY_UNIT = r"(ГБ|ТБ|Gb|Tb|GB|TB)"
RAM_AND_STORAGE = rf"(\d+)\s*{MEMORY_UNIT}\s*/\s*(\d+)\s*{MEMORY_UNIT}"
STORAGE_ONLY = rf"(\d+)\s*{MEMORY_UNIT}"
CONTROL_CHARS = r"[\x00-\x1f\x7f]"
PRICE_TOLERANCE = 0.05
BRAND_NAMES = {"Zte": "ZTE", "Oneplus": "OnePlus", "Hmd": "HMD", "Tcl": "TCL"}
COLUMNS = [
    "product_id", "scrape_date", "name", "brand", "model", "ram_gb", "storage_gb", "color",
    "price_kzt", "installment_price_kzt", "installment_months", "rating", "reviews_count",
    "bonus_percent", "has_gift", "page", "position", "url", "image_url", "scraped_at",
]


def load_raw(raw_path):
    with open(raw_path, encoding="utf-8") as file:
        document = json.load(file)
    frame = pd.DataFrame(document["records"])
    frame["scrape_date"] = document["scrape_date"]
    return frame


def remove_duplicates(frame):
    before = len(frame)
    frame = frame.drop_duplicates()
    frame = frame.drop_duplicates(subset=["product_id"], keep="first")
    logger.info("Duplicates removed: %s", before - len(frame))
    return frame, before - len(frame)


def to_number(series):
    digits = series.astype("string").str.replace(r"[^\d]", "", regex=True)
    return pd.to_numeric(digits.replace("", pd.NA), errors="coerce")


def convert_types(frame):
    broken_price = frame["price"].astype("string").str.contains(CONTROL_CHARS, regex=True).fillna(False)
    frame["product_id"] = to_number(frame["product_id"])
    frame["price_kzt"] = to_number(frame["price"]).where(~broken_price)
    logger.info("Prices with broken characters set to missing: %s", int(broken_price.sum()))
    frame["installment_price_kzt"] = to_number(frame["installment_price"])
    frame["installment_months"] = to_number(frame["installment_months"])
    frame["reviews_count"] = to_number(frame["reviews"])
    frame["bonus_percent"] = to_number(frame["bonus"])
    rating_code = frame["rating_class"].astype("string").str.extract(r"_(\d+)\b")[0]
    frame["rating"] = pd.to_numeric(rating_code, errors="coerce") / 10
    frame["scraped_at"] = pd.to_datetime(frame["scraped_at"], errors="coerce")
    return frame.drop(columns=["price", "installment_price", "reviews", "bonus", "rating_class"])


def normalize_text(frame):
    frame["name"] = frame["name"].astype("string").str.replace(CONTROL_CHARS, "", regex=True)
    frame["name"] = frame["name"].str.replace(r"\s+", " ", regex=True).str.strip()
    frame["has_gift"] = frame["name"].str.contains(r"\s\+\s", regex=True).fillna(False).astype(int)
    frame["name"] = frame["name"].str.replace(r"\s\+\s.*$", "", regex=True).str.strip()
    frame["brand"] = frame["name"].str.split().str[0].str.title().replace(BRAND_NAMES)
    frame["url"] = frame["url"].astype("string").str.split("?").str[0]
    return frame


def memory_in_gb(value, unit):
    number = pd.to_numeric(value, errors="coerce")
    is_terabyte = unit.astype("string").str.upper().isin(["ТБ", "TB"]).fillna(False)
    return number.where(~is_terabyte, number * 1024)


def extract_specs(frame):
    pair = frame["name"].str.extract(RAM_AND_STORAGE)
    single = frame["name"].str.extract(STORAGE_ONLY)
    frame["ram_gb"] = memory_in_gb(pair[0], pair[1])
    frame["storage_gb"] = memory_in_gb(pair[2], pair[3]).fillna(memory_in_gb(single[0], single[1]))
    before_memory = frame["name"].str.extract(rf"^(.*?)\s+\d+\s*{MEMORY_UNIT}")[0]
    frame["model"] = before_memory.str.split(n=1).str[1].str.strip()
    last_word = frame["name"].str.split().str[-1]
    is_color = last_word.str.fullmatch(r"[а-яё-]+", case=False).fillna(False).astype(bool)
    frame["color"] = last_word.where(is_color).str.lower()
    return frame


def handle_missing(frame):
    missing_before = frame.isna().sum()
    missing_before = missing_before[missing_before > 0].to_dict()
    before = len(frame)
    frame = frame.dropna(subset=["product_id", "name", "price_kzt"])
    frame["reviews_count"] = frame["reviews_count"].fillna(0)
    frame.loc[frame["reviews_count"] == 0, "rating"] = np.nan
    frame["bonus_percent"] = frame["bonus_percent"].fillna(0)
    frame["installment_months"] = frame["installment_months"].fillna(0)
    frame["color"] = frame["color"].fillna("unknown")
    frame["model"] = frame["model"].fillna(frame["name"].str.split(n=1).str[1])
    logger.info("Missing values before filling: %s", missing_before)
    logger.info("Rows removed without id, name or price: %s", before - len(frame))
    return frame, missing_before, before - len(frame)


def remove_invalid(frame):
    before = len(frame)
    installment_total = frame["installment_price_kzt"] * frame["installment_months"]
    price_matches_installment = (
        installment_total.isna()
        | (installment_total == 0)
        | ((frame["price_kzt"] - installment_total).abs() <= frame["price_kzt"] * PRICE_TOLERANCE)
    )
    valid = (
        (frame["price_kzt"] > 0)
        & (frame["rating"].isna() | frame["rating"].between(0, 5))
        & (frame["reviews_count"] >= 0)
        & price_matches_installment.fillna(False)
    )
    frame = frame[valid]
    logger.info("Invalid rows removed: %s", before - len(frame))
    return frame, before - len(frame)


def finalize(frame):
    for column in ["product_id", "price_kzt", "installment_months", "reviews_count", "bonus_percent", "has_gift", "page", "position"]:
        frame[column] = frame[column].astype("int64")
    for column in ["installment_price_kzt", "ram_gb", "storage_gb"]:
        frame[column] = frame[column].astype("Int64")
    frame["scraped_at"] = frame["scraped_at"].dt.strftime("%Y-%m-%d %H:%M:%S")
    return frame[COLUMNS].sort_values(["page", "position"]).reset_index(drop=True)


def clean(raw_path, scrape_date=None):
    frame = load_raw(raw_path)
    scrape_date = scrape_date or frame["scrape_date"].iloc[0]
    raw_rows = len(frame)
    logger.info("Loaded %s raw records from %s", raw_rows, raw_path)
    frame, duplicates = remove_duplicates(frame)
    frame = convert_types(frame)
    frame = normalize_text(frame)
    frame = extract_specs(frame)
    frame, missing_before, dropped_missing = handle_missing(frame)
    frame, invalid = remove_invalid(frame)
    frame = finalize(frame)
    path = config.clean_path(scrape_date)
    config.ensure_dirs()
    frame.to_csv(path, index=False)
    stats = {
        "scrape_date": scrape_date,
        "raw_records": raw_rows,
        "duplicates_removed": duplicates,
        "missing_before": missing_before,
        "rows_without_required_fields": dropped_missing,
        "invalid_removed": invalid,
        "clean_records": len(frame),
        "brands": int(frame["brand"].nunique()),
        "clean_path": str(path),
    }
    config.save_stats("cleaner", stats)
    logger.info("Clean records: %s of %s, saved to %s", len(frame), raw_rows, path)
    if len(frame) < config.MIN_RECORDS:
        logger.warning("Only %s clean records, minimum is %s", len(frame), config.MIN_RECORDS)
    return stats


def parse_args():
    parser = argparse.ArgumentParser(description="Clean scraped Kaspi.kz smartphones")
    parser.add_argument("--date", default=config.today())
    return parser.parse_args()


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    args = parse_args()
    raw_path = config.raw_path(args.date)
    if not raw_path.exists():
        logger.error("Raw file %s not found, run the scraper first", raw_path)
        sys.exit(1)
    stats = clean(raw_path, args.date)
    print(json.dumps(stats, indent=2, ensure_ascii=False))
    print(pd.read_csv(stats["clean_path"]).head(5).to_string(index=False))


if __name__ == "__main__":
    main()
