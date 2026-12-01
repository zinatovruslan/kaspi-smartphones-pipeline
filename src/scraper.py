import argparse
import json
import logging
import sys
import time

from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
from playwright.sync_api import sync_playwright

from src import config

logger = logging.getLogger(__name__)

CARD_SELECTOR = ".item-card"
CITY_DIALOG_SELECTOR = "[data-dialog-id='modal-current-location']"
NEXT_BUTTON_TEXT = "Следующая"

EXTRACT_CARDS_JS = """
cards => cards.map((card, index) => {
    const find = selector => card.querySelector(selector);
    const text = selector => find(selector) ? find(selector).innerText.trim() : null;
    const prices = card.querySelectorAll('.item-card__prices-price');
    const link = find('.item-card__name-link');
    const rating = find('.item-card__rating .rating');
    const image = find('.item-card__image');
    return {
        product_id: card.getAttribute('data-product-id'),
        name: link ? link.innerText.trim() : null,
        url: link ? link.href : null,
        price: prices.length > 0 ? prices[0].innerText.trim() : null,
        installment_price: prices.length > 1 ? prices[1].innerText.trim() : null,
        installment_months: text('.item-card__add-info'),
        rating_class: rating ? rating.className : null,
        reviews: text('.item-card__rating a'),
        bonus: text('.bonus-badge__sum-text'),
        image_url: image ? image.src : null,
        position: index + 1
    };
})
"""


class ScraperError(Exception):
    pass


def category_url():
    return f"{config.CATEGORY_URL}?c={config.CITY_CODE}"


def open_category(page, url):
    for attempt in range(1, config.PAGE_LOAD_ATTEMPTS + 1):
        try:
            logger.info("Opening %s (attempt %s/%s)", url, attempt, config.PAGE_LOAD_ATTEMPTS)
            page.goto(url, timeout=config.PAGE_TIMEOUT_MS, wait_until="domcontentloaded")
            page.wait_for_selector(CARD_SELECTOR, timeout=config.PAGE_TIMEOUT_MS)
            logger.info("Page title: %s", page.title())
            return
        except PlaywrightTimeoutError:
            logger.warning("Product cards did not appear, attempt %s failed", attempt)
            time.sleep(2 * attempt)
    raise ScraperError(f"Product list was not loaded after {config.PAGE_LOAD_ATTEMPTS} attempts")


def choose_city(page):
    dialog = page.locator(CITY_DIALOG_SELECTOR)
    try:
        dialog.wait_for(state="visible", timeout=5000)
    except PlaywrightTimeoutError:
        logger.info("City dialog did not appear")
        return
    dialog.locator(f"a[data-city-id='{config.CITY_CODE}']").click()
    dialog.wait_for(state="detached", timeout=config.PAGE_TIMEOUT_MS)
    page.wait_for_selector(CARD_SELECTOR, timeout=config.PAGE_TIMEOUT_MS)
    logger.info("City dialog closed, selected city: %s", config.CITY_NAME)


def read_cards(page):
    return page.eval_on_selector_all(CARD_SELECTOR, EXTRACT_CARDS_JS)


def first_product_id(page):
    return page.evaluate(
        "() => { const card = document.querySelector('.item-card'); return card ? card.getAttribute('data-product-id') : null; }"
    )


def wait_for_new_cards(page, old_first_id):
    page.wait_for_function(
        """firstId => {
            const card = document.querySelector('.item-card');
            return card !== null && card.getAttribute('data-product-id') !== firstId;
        }""",
        arg=old_first_id,
        timeout=config.PAGE_TIMEOUT_MS,
    )


def go_to_next_page(page, old_first_id):
    next_button = page.locator("li.pagination__el", has_text=NEXT_BUTTON_TEXT)
    if next_button.count() == 0:
        return False
    if "_disabled" in (next_button.first.get_attribute("class") or ""):
        return False
    time.sleep(config.PAGE_DELAY_SECONDS)
    for attempt in range(1, config.PAGE_LOAD_ATTEMPTS + 1):
        if first_product_id(page) == old_first_id:
            next_button.first.click()
        try:
            wait_for_new_cards(page, old_first_id)
            page.wait_for_timeout(800)
            return True
        except PlaywrightTimeoutError:
            logger.warning("Next page did not load, attempt %s/%s", attempt, config.PAGE_LOAD_ATTEMPTS)
            time.sleep(config.PAGE_DELAY_SECONDS)
    raise PlaywrightTimeoutError("Next page did not load")


def collect_products(page, max_pages):
    products = []
    pages_scraped = 0
    for page_number in range(1, max_pages + 1):
        cards = read_cards(page)
        if not cards:
            logger.warning("Page %s has no product cards, stopping", page_number)
            break
        scraped_at = config.now().isoformat(timespec="seconds")
        for card in cards:
            card["page"] = page_number
            card["scraped_at"] = scraped_at
        products.extend(cards)
        pages_scraped = page_number
        logger.info("Page %s: %s products, total %s", page_number, len(cards), len(products))
        if page_number == max_pages:
            break
        try:
            if not go_to_next_page(page, cards[0]["product_id"]):
                logger.info("Last page reached")
                break
        except PlaywrightTimeoutError:
            screenshot = config.DATA_DIR / f"error_page_{page_number + 1}.png"
            page.screenshot(path=str(screenshot))
            logger.warning("Next page did not load after page %s, screenshot: %s", page_number, screenshot)
            break
    return products, pages_scraped


def save_raw(products, scrape_date, pages_scraped, url):
    config.ensure_dirs()
    path = config.raw_path(scrape_date)
    document = {
        "source": "kaspi.kz",
        "category_url": url,
        "city": config.CITY_NAME,
        "scrape_date": scrape_date,
        "collected_at": config.now().isoformat(timespec="seconds"),
        "pages": pages_scraped,
        "records": products,
    }
    with open(path, "w", encoding="utf-8") as file:
        json.dump(document, file, ensure_ascii=False, indent=1)
    return path


def scrape(max_pages=None, scrape_date=None):
    max_pages = max_pages or config.MAX_PAGES
    scrape_date = scrape_date or config.today()
    url = category_url()
    started = time.time()
    logger.info(
        "Scraping Kaspi.kz smartphones for %s, up to %s pages, %s s between pages",
        config.CITY_NAME, max_pages, config.PAGE_DELAY_SECONDS,
    )
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=config.HEADLESS, executable_path=config.BROWSER_PATH)
        try:
            context = browser.new_context(
                user_agent=config.USER_AGENT,
                locale="ru-RU",
                viewport={"width": 1400, "height": 1000},
            )
            page = context.new_page()
            open_category(page, url)
            choose_city(page)
            products, pages_scraped = collect_products(page, max_pages)
        finally:
            browser.close()
    if not products:
        raise ScraperError("No products were scraped")
    if pages_scraped < max_pages and len(products) < config.MIN_RECORDS:
        raise ScraperError(f"Scraping stopped after {pages_scraped} pages with {len(products)} products")
    path = save_raw(products, scrape_date, pages_scraped, url)
    unique_ids = len({product["product_id"] for product in products})
    stats = {
        "scrape_date": scrape_date,
        "pages": pages_scraped,
        "scraped": len(products),
        "unique_products": unique_ids,
        "seconds": round(time.time() - started, 1),
        "raw_path": str(path),
    }
    config.save_stats("scraper", stats)
    logger.info("Scraped %s products (%s unique) from %s pages in %s s", len(products), unique_ids, pages_scraped, stats["seconds"])
    logger.info("Raw data saved to %s", path)
    if len(products) < config.MIN_RECORDS:
        logger.warning("Only %s products scraped, minimum is %s", len(products), config.MIN_RECORDS)
    return stats


def parse_args():
    parser = argparse.ArgumentParser(description="Scrape smartphones from Kaspi.kz with Playwright")
    parser.add_argument("--pages", type=int, default=config.MAX_PAGES)
    return parser.parse_args()


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    args = parse_args()
    try:
        stats = scrape(max_pages=args.pages)
    except (ScraperError, PlaywrightError) as error:
        logger.error("Scraping failed: %s", error)
        sys.exit(1)
    print(json.dumps(stats, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
