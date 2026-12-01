# Kaspi.kz Smartphones Pipeline

Final project for the course **Data Collection and Preparation** (KBTU, Fall 2026).

A mini data pipeline "from website to database": smartphones are scraped from the Kaspi.kz catalog with Playwright, cleaned with pandas, saved into a SQLite3 table and the whole workflow runs every day in Apache Airflow.

**Team**

| Participant | Name | ID | Part |
|---|---|---|---|
| 1 | Tuimebayev Doszhan | 23B030405 | Website analysis and scraping (`src/config.py`, `src/scraper.py`) |
| 2 | | | Cleaning and preprocessing (`src/cleaner.py`) |
| 3 | | | SQLite storage (`sql/create_table.sql`, `src/loader.py`, `src/show_table.py`, `sql/queries.sql`) |
| 4 | | | Airflow automation (`airflow_dag.py`, `Dockerfile`, `docker-compose.yml`), README |

Other members: Shoibek Arman (23B030412), Akhmetova Kamila (23B030786), Zinatov Ruslan (24B031807).

## 1. Website

- Website: Kaspi.kz Shop, category "Smartphones" – https://kaspi.kz/shop/c/smartphones/
- City: Almaty (city code `750000000`, the page is opened as `?c=750000000`)
- Why it is dynamic: the product list is rendered by JavaScript. The HTML that the server returns has no product cards at all (0 elements `.item-card`), after rendering in a browser the page has 24 cards. The next page is loaded by JavaScript when the "Следующая →" button is clicked, so a simple `requests` + BeautifulSoup scraper cannot collect the data.
- One product card gives: product id, name, link, price, installment price and number of months, rating, number of reviews, Kaspi bonus percent and image.
- On the first visit the page opens the dialog "Выберите Ваш город"; the scraper selects Almaty in this dialog.
- robots.txt (https://kaspi.kz/robots.txt) does not disallow `/shop/c/`. It has `Crawl-delay: 10` and `Visit-time: 0400-0845` (GMT), so the scraper waits 10 seconds before every next page and the DAG runs at 09:30 Almaty time (04:30 GMT).

## 2. Project structure

```
kaspi-smartphones-pipeline/
├── README.md
├── requirements.txt
├── airflow_dag.py              Airflow DAG: scrape -> clean -> load -> check
├── Dockerfile                  Airflow 3.4.0 + Playwright + Chromium
├── docker-compose.yml          one container, Airflow UI on http://localhost:8080
├── .airflowignore              Airflow reads only airflow_dag.py
├── sql/
│   ├── create_table.sql        table schema
│   └── queries.sql             queries to check the table
├── src/
│   ├── config.py               settings and paths
│   ├── scraper.py              Playwright scraper
│   ├── cleaner.py              cleaning and preprocessing
│   ├── loader.py               SQLite loading and data quality check
│   ├── run_pipeline.py         the same pipeline without Airflow
│   └── show_table.py           prints the schema and results of sql/queries.sql
└── data/
    ├── raw/                    kaspi_smartphones_<date>.json (raw scraped data)
    ├── clean/                  kaspi_smartphones_<date>.csv (clean data)
    ├── stats/                  numbers of the last run of every step
    └── output.db               SQLite database
```

## 3. Table schema

Table `smartphones` (full script: `sql/create_table.sql`). One row is one product on one day, so the primary key is `(product_id, scrape_date)`. Every daily run adds a new snapshot and a repeated run on the same day updates the rows instead of creating duplicates (`INSERT ... ON CONFLICT DO UPDATE`).

| Column | Type | Description |
|---|---|---|
| product_id | INTEGER | Kaspi product id |
| scrape_date | TEXT | date of scraping (Asia/Almaty) |
| name | TEXT | product name without gifts |
| brand | TEXT | brand, normalized (REDMI -> Redmi) |
| model | TEXT | model from the name |
| ram_gb | INTEGER | RAM in GB (NULL for iPhones, Kaspi does not show it) |
| storage_gb | INTEGER | storage in GB (1 TB = 1024 GB) |
| color | TEXT | color from the name, `unknown` if there is no color |
| price_kzt | INTEGER | price in tenge |
| installment_price_kzt | INTEGER | monthly payment in installments |
| installment_months | INTEGER | number of months for installments |
| rating | REAL | rating 0–5, NULL if there are no reviews |
| reviews_count | INTEGER | number of reviews |
| bonus_percent | INTEGER | Kaspi bonus percent |
| has_gift | INTEGER | 1 if a gift or accessory comes with the phone |
| page, position | INTEGER | place of the product in the catalog |
| url, image_url | TEXT | links to the product and the image |
| scraped_at | TEXT | time when the page was scraped |
| loaded_at | TEXT | time when the row was loaded |

## 4. How to run Airflow (recommended, Docker)

Requirements: Docker Desktop (Windows / macOS) or Docker Engine (Linux).

```bash
docker compose up -d --build
```

The first build takes several minutes. Then:

1. Open http://localhost:8080 (the login page is disabled for local use).
2. Open the DAG `kaspi_smartphones_pipeline` and turn it on (toggle in the top right corner). Airflow starts the run for the last day automatically, after that the DAG runs once a day at 09:30 (Asia/Almaty).
3. To start it right now press **Trigger**.
4. Open the run, click a task (`scrape_kaspi`, `clean_data`, `load_to_sqlite`, `check_database`) and open **Logs**.

The database appears in `data/output.db` on your computer because the project folder is mounted into the container.

Useful commands:

```bash
docker compose logs -f airflow
docker exec -it kaspi-airflow airflow dags list
docker exec -it kaspi-airflow airflow dags trigger kaspi_smartphones_pipeline
docker exec -it kaspi-airflow airflow dags list-runs kaspi_smartphones_pipeline
docker exec -it kaspi-airflow python -m src.show_table
docker compose down
```

### Airflow without Docker (Linux, macOS or WSL)

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt --constraint https://raw.githubusercontent.com/apache/airflow/constraints-3.4.0/constraints-3.12.txt
playwright install --with-deps chromium
export AIRFLOW_HOME=$(pwd)/airflow_home
export AIRFLOW__CORE__DAGS_FOLDER=$(pwd)
export AIRFLOW__CORE__LOAD_EXAMPLES=False
export AIRFLOW__CORE__DEFAULT_TIMEZONE=Asia/Almaty
export AIRFLOW__CORE__SIMPLE_AUTH_MANAGER_ALL_ADMINS=True
airflow standalone
```

Use the constraints file for your Python version (`constraints-3.12.txt`, `constraints-3.13.txt`, ...).

## 5. How to run scraping and the other steps without Airflow

Inside the container (`docker exec -it kaspi-airflow bash`) or in the virtual environment:

```bash
python -m src.scraper --pages 20
python -m src.cleaner
python -m src.loader
python -m src.loader --check
python -m src.show_table
```

Or all steps in one command:

```bash
python -m src.run_pipeline --pages 20
```

Settings can be changed with environment variables: `MAX_PAGES` (default 20), `PAGE_DELAY_SECONDS` (default 10, from Crawl-delay), `KASPI_CITY_CODE` (default 750000000 – Almaty), `HEADLESS=false` to see the browser.

## 6. Airflow DAG

- DAG id: `kaspi_smartphones_pipeline`
- Schedule: `30 9 * * *` in Asia/Almaty (once every 24 hours, inside Visit-time of robots.txt), `catchup=False`, `max_active_runs=1`
- Tasks: `scrape_kaspi` -> `clean_data` -> `load_to_sqlite` -> `check_database`
- Retries: 2 retries with 5 minutes delay, timeout 30 minutes for every task; the scraper also tries to open the page 3 times
- Logging: every step writes INFO logs (pages, number of products, removed rows, inserted and updated rows, check results). Logs are in the Airflow UI → task → Logs.
- `check_database` fails the run if the table has less than 200 rows for the day, duplicate keys or empty required fields.

## 7. Expected output

After one successful run (example from 29.11.2026):

- `scrape_kaspi`: 20 pages × 24 products = 480 products, about 4–5 minutes (10 seconds pause between pages)
- `clean_data`: 480 clean records, 0 duplicates, missing values filled or kept as NULL (a price with broken characters is removed)
- `load_to_sqlite`: 480 rows inserted (a second run on the same day inserts only new products and updates the others)
- `check_database`: 480 rows for the date, 0 duplicate keys, 0 empty required fields, "Data quality check passed"
- Files: `data/raw/kaspi_smartphones_2026-11-29.json`, `data/clean/kaspi_smartphones_2026-11-29.csv`, `data/output.db`

The numbers depend on the day because the catalog changes.

## 8. Notes

- Kaspi.kz may change the page layout. The selectors are in `src/scraper.py` (`.item-card`, `.item-card__name-link`, `.item-card__prices-price`, `li.pagination__el`).
- The scraper opens no more than 20 pages once a day with a 10 second pause between pages, so the load on the website is small.
- Cleaning rule for prices: the price must be close to the installment total (monthly payment × months, Kaspi 0-0-24 has no overpayment). This removes prices that were read wrongly.
