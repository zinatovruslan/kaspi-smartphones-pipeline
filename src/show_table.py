import sqlite3
import sys
from pathlib import Path

import pandas as pd

from src import config

QUERIES_PATH = config.BASE_DIR / "sql" / "queries.sql"


def read_queries(path):
    text = Path(path).read_text(encoding="utf-8")
    return [query.strip() for query in text.split(";") if query.strip()]


def main():
    if not config.DB_PATH.exists():
        print(f"Database {config.DB_PATH} not found, run the pipeline first")
        sys.exit(1)
    pd.set_option("display.width", 200)
    pd.set_option("display.max_columns", 20)
    connection = sqlite3.connect(config.DB_PATH)
    try:
        schema = connection.execute("SELECT sql FROM sqlite_master WHERE name = ?", (config.TABLE_NAME,)).fetchone()
        print(schema[0] if schema else "Table not found")
        for number, query in enumerate(read_queries(QUERIES_PATH), start=1):
            print(f"\nQuery {number}:\n{query}\n")
            result = pd.read_sql_query(query, connection)
            print(result.to_string(index=False) if not result.empty else "(no rows)")
    finally:
        connection.close()


if __name__ == "__main__":
    main()
