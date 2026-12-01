SELECT COUNT(*) AS rows_total,
       COUNT(DISTINCT product_id) AS products,
       COUNT(DISTINCT scrape_date) AS days,
       MIN(scrape_date) AS first_date,
       MAX(scrape_date) AS last_date
FROM smartphones;

SELECT scrape_date, COUNT(*) AS products, ROUND(AVG(price_kzt)) AS avg_price_kzt
FROM smartphones
GROUP BY scrape_date
ORDER BY scrape_date;

SELECT product_id, brand, model, storage_gb, color, price_kzt, rating, reviews_count
FROM smartphones
WHERE scrape_date = (SELECT MAX(scrape_date) FROM smartphones)
ORDER BY page, position
LIMIT 10;

SELECT brand,
       COUNT(*) AS products,
       MIN(price_kzt) AS min_price_kzt,
       ROUND(AVG(price_kzt)) AS avg_price_kzt,
       MAX(price_kzt) AS max_price_kzt
FROM smartphones
WHERE scrape_date = (SELECT MAX(scrape_date) FROM smartphones)
GROUP BY brand
ORDER BY products DESC
LIMIT 10;

SELECT storage_gb, COUNT(*) AS products, ROUND(AVG(price_kzt)) AS avg_price_kzt
FROM smartphones
WHERE scrape_date = (SELECT MAX(scrape_date) FROM smartphones) AND storage_gb IS NOT NULL
GROUP BY storage_gb
ORDER BY storage_gb;

SELECT name, price_kzt, rating, reviews_count
FROM smartphones
WHERE scrape_date = (SELECT MAX(scrape_date) FROM smartphones)
ORDER BY reviews_count DESC
LIMIT 5;

SELECT product_id, scrape_date, COUNT(*) AS copies
FROM smartphones
GROUP BY product_id, scrape_date
HAVING COUNT(*) > 1;
