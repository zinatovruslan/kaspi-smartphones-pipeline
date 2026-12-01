CREATE TABLE IF NOT EXISTS smartphones (
    product_id            INTEGER NOT NULL,
    scrape_date           TEXT    NOT NULL,
    name                  TEXT    NOT NULL,
    brand                 TEXT    NOT NULL,
    model                 TEXT,
    ram_gb                INTEGER,
    storage_gb            INTEGER,
    color                 TEXT    NOT NULL DEFAULT 'unknown',
    price_kzt             INTEGER NOT NULL CHECK (price_kzt > 0),
    installment_price_kzt INTEGER,
    installment_months    INTEGER NOT NULL DEFAULT 0,
    rating                REAL    CHECK (rating BETWEEN 0 AND 5),
    reviews_count         INTEGER NOT NULL DEFAULT 0 CHECK (reviews_count >= 0),
    bonus_percent         INTEGER NOT NULL DEFAULT 0,
    has_gift              INTEGER NOT NULL DEFAULT 0 CHECK (has_gift IN (0, 1)),
    page                  INTEGER NOT NULL,
    position              INTEGER NOT NULL,
    url                   TEXT    NOT NULL,
    image_url             TEXT,
    scraped_at            TEXT    NOT NULL,
    loaded_at             TEXT    NOT NULL DEFAULT (datetime('now', 'localtime')),
    PRIMARY KEY (product_id, scrape_date)
);

CREATE INDEX IF NOT EXISTS idx_smartphones_brand ON smartphones (brand);
CREATE INDEX IF NOT EXISTS idx_smartphones_date ON smartphones (scrape_date);
