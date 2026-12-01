import argparse
import json
import logging
import sqlite3
import sys

import pandas as pd

from src import config

logger = logging.getLogger(__name__)

COLUMNS = [
    "product_id", "scrape_date", "name", "brand", "model", "ram_gb", "storage_gb", "color",
    "price_kzt", "installment_price_kzt", "installment_months", "rating", "reviews_count",
    "bonus_percent", "has_gift", "page", "position", "url", "image_url", "scraped_at",
]
KEY_COLUMNS = ["product_id", "scrape_date"]


class DataQualityError(Exception):
    pass


def connect():
    config.ensure_dirs()
    return sqlite3.connect(config.DB_PATH)


def create_table(connection):
    with open(config.SCHEMA_PATH, encoding="utf-8") as file:
        connection.executescript(file.read())


def build_upsert_sql():
    columns = ", ".join(COLUMNS)
    placeholders = ", ".join("?" for _ in COLUMNS)
    updates = ", ".join(f"{column} = excluded.{column}" for column in COLUMNS if column not in KEY_COLUMNS)
    return (
        f"INSERT INTO {config.TABLE_NAME} ({columns}) VALUES ({placeholders}) "
        f"ON CONFLICT (product_id, scrape_date) DO UPDATE SET {updates}, "
        "loaded_at = datetime('now', 'localtime')"
    )


def read_clean_file(clean_path):
    frame = pd.read_csv(clean_path, dtype={"scrape_date": str})
    frame = frame[COLUMNS].astype(object).where(frame[COLUMNS].notna(), None)
    return [tuple(row) for row in frame.itertuples(index=False, name=None)]


def count_rows(connection, scrape_date=None):
    if scrape_date is None:
        return connection.execute(f"SELECT COUNT(*) FROM {config.TABLE_NAME}").fetchone()[0]
    query = f"SELECT COUNT(*) FROM {config.TABLE_NAME} WHERE scrape_date = ?"
    return connection.execute(query, (scrape_date,)).fetchone()[0]


def load(clean_path, scrape_date):
    rows = read_clean_file(clean_path)
    connection = connect()
    try:
        create_table(connection)
        before = count_rows(connection, scrape_date)
        with connection:
            connection.executemany(build_upsert_sql(), rows)
        after = count_rows(connection, scrape_date)
        total = count_rows(connection)
    finally:
        connection.close()
    stats = {
        "scrape_date": scrape_date,
        "rows_in_file": len(rows),
        "inserted": after - before,
        "updated": len(rows) - (after - before),
        "rows_for_date": after,
        "total_rows": total,
        "db_path": str(config.DB_PATH),
    }
    config.save_stats("loader", stats)
    logger.info("Loaded %s rows into %s: %s new, %s updated", len(rows), config.DB_PATH, stats["inserted"], stats["updated"])
    logger.info("Rows for %s: %s, rows in table: %s", scrape_date, after, total)
    return stats


def check_database(scrape_date, loaded_rows=None):
    connection = connect()
    try:
        table = config.TABLE_NAME
        rows_for_date = count_rows(connection, scrape_date)
        total_rows = count_rows(connection)
        duplicates = connection.execute(
            f"SELECT COUNT(*) FROM (SELECT product_id, scrape_date FROM {table} "
            "GROUP BY product_id, scrape_date HAVING COUNT(*) > 1)"
        ).fetchone()[0]
        missing_required = connection.execute(
            f"SELECT COUNT(*) FROM {table} WHERE name IS NULL OR brand IS NULL OR price_kzt IS NULL"
        ).fetchone()[0]
        dates = [row[0] for row in connection.execute(f"SELECT DISTINCT scrape_date FROM {table} ORDER BY scrape_date")]
        brands = pd.read_sql_query(
            f"SELECT brand, COUNT(*) AS products, ROUND(AVG(price_kzt)) AS avg_price_kzt "
            f"FROM {table} WHERE scrape_date = ? GROUP BY brand ORDER BY products DESC LIMIT 5",
            connection,
            params=(scrape_date,),
        )
    finally:
        connection.close()
    stats = {
        "scrape_date": scrape_date,
        "loaded_rows": loaded_rows,
        "rows_for_date": rows_for_date,
        "total_rows": total_rows,
        "duplicate_keys": duplicates,
        "missing_required": missing_required,
        "dates_in_table": dates,
        "top_brands": brands.to_dict(orient="records"),
    }
    config.save_stats("check", stats)
    logger.info("Check for %s: %s rows, %s duplicate keys, %s rows with missing required fields", scrape_date, rows_for_date, duplicates, missing_required)
    logger.info("Top brands:\n%s", brands.to_string(index=False))
    if rows_for_date < config.MIN_RECORDS:
        raise DataQualityError(f"Only {rows_for_date} rows for {scrape_date}, expected at least {config.MIN_RECORDS}")
    if loaded_rows is not None and loaded_rows < config.MIN_RECORDS:
        raise DataQualityError(f"Only {loaded_rows} rows were loaded in this run, expected at least {config.MIN_RECORDS}")
    if duplicates or missing_required:
        raise DataQualityError("Table has duplicate keys or missing required values")
    logger.info("Data quality check passed")
    return stats


def parse_args():
    parser = argparse.ArgumentParser(description="Load clean Kaspi.kz smartphones into SQLite")
    parser.add_argument("--date", default=config.today())
    parser.add_argument("--check", action="store_true")
    return parser.parse_args()


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    args = parse_args()
    try:
        if not args.check:
            clean_path = config.clean_path(args.date)
            if not clean_path.exists():
                logger.error("Clean file %s not found, run the cleaner first", clean_path)
                sys.exit(1)
            print(json.dumps(load(clean_path, args.date), indent=2, ensure_ascii=False))
        print(json.dumps(check_database(args.date), indent=2, ensure_ascii=False))
    except (sqlite3.Error, DataQualityError) as error:
        logger.error("Loading failed: %s", error)
        sys.exit(1)


if __name__ == "__main__":
    main()
