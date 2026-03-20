"""
Reddit Community Scraper
========================
Scrapes top communities for given app keywords from Reddit search.

Features:
  - Selenium-based browsing to handle dynamic JS rendering
  - Automatic captcha pause on first query
  - Parallel metadata enrichment for speed
  - Exports: Community name, description, subscriber count, creation date, weekly visitors

Author: Chris
"""

import argparse
import json
import re
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from typing import Dict, List
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from urllib.parse import quote_plus

from selenium import webdriver
from selenium.common.exceptions import NoSuchElementException, TimeoutException, WebDriverException
from selenium.webdriver.common.by import By
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait


# ============================================================================
# CONFIGURATION
# ============================================================================

# List of app keywords to scrape communities for
APP_LIST = [
    "instagram",
    "discord",
    # Add more apps here as needed
]

# Target number of communities toextract per app
TARGET_COMMUNITIES = 30

# Reddit search URL template
REDDIT_SEARCH_URL = "https://www.reddit.com/search/?q={query}&type=communities"

# Result container selectors (tried in order)
RESULT_SELECTORS = [
    "div[data-testid='subreddit-result']",
    "faceplate-search-result",
    "shreddit-post",
]

# Subreddit name link selectors (tried in order)
NAME_SELECTORS = [
    "a[data-testid='subreddit-name']",
    "a[href*='/r/']",
]

# Non-community navigation element names to skip
SKIP_NAMES = {"popular", "all", "random", "mod", "settings"}


# ============================================================================
# SELENIUM DRIVER MANAGEMENT
# ============================================================================

def build_chrome_driver(headless: bool = False) -> webdriver.Chrome:
    """
    Create and configure a Chrome WebDriver instance.
    
    Args:
        headless: If True, run without GUI.
    
    Returns:
        Configured Chrome WebDriver instance.
    """
    options = Options()
    if headless:
        options.add_argument("--headless=new")
    options.add_argument("--disable-blink-features=AutomationControlled")
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")
    options.add_argument("--window-size=1920,1080")
    options.add_argument("--lang=en-US")
    options.add_argument(
        "user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
    )
    return webdriver.Chrome(options=options)


# ============================================================================
# DOM PARSING HELPERS
# ============================================================================

def safe_text(parent, selectors: List[str]) -> str:
    """Safely extract text from an element using fallback selectors."""
    for selector in selectors:
        try:
            text = parent.find_element(By.CSS_SELECTOR, selector).text.strip()
            if text:
                return text
        except NoSuchElementException:
            continue
    return ""


def safe_href(parent, selectors: List[str]) -> str:
    """Safely extract href from an element using fallback selectors."""
    for selector in selectors:
        try:
            href = parent.find_element(By.CSS_SELECTOR, selector).get_attribute("href")
            if href:
                return href
        except NoSuchElementException:
            continue
    return ""


# ============================================================================
# DOM EXTRACTION (STRUCTURED RESULTS AND FALLBACK)
# ============================================================================

def extract_communities_from_cards(driver, max_results: int) -> List[Dict[str, str]]:
    """Extract community info from structured Reddit result cards."""
    result_selector = ", ".join(RESULT_SELECTORS)
    cards = driver.find_elements(By.CSS_SELECTOR, result_selector)
    
    communities: List[Dict[str, str]] = []
    seen = set()

    for card in cards:
        name = safe_text(card, NAME_SELECTORS)
        link = safe_href(card, NAME_SELECTORS)
        if not name or not link:
            continue

        clean_name = name.replace("r/", "").strip()
        if not clean_name or clean_name in seen:
            continue

        description = safe_text(
            card,
            [
                "p[data-testid='subreddit-description']",
                "div[data-testid='subreddit-description']",
            ],
        )
        subscribers = safe_text(
            card,
            [
                "span[data-testid='subscribers']",
                "faceplate-number",
            ],
        )

        communities.append(
            {
                "name": clean_name,
                "title": name,
                "url": link,
                "description": description,
                "subscribers": subscribers or "N/A",
            }
        )
        seen.add(clean_name)

        if len(communities) >= max_results:
            break

    return communities


def extract_communities_from_links(driver, max_results: int) -> List[Dict[str, str]]:
    """
    Fallback extraction: parse subreddit links when card wrappers unavailable.
    Useful when Reddit DOM changes or CSS selectors no longer match.
    """
    anchors = driver.find_elements(By.CSS_SELECTOR, "a[href*='/r/']")
    communities: List[Dict[str, str]] = []
    seen = set()

    for anchor in anchors:
        href = (anchor.get_attribute("href") or "").strip()
        if not href:
            continue

        match = re.search(r"/r/([A-Za-z0-9_]+)/?", href)
        if not match:
            continue

        name = match.group(1)
        if name.lower() in SKIP_NAMES or name in seen:
            continue

        text = (anchor.text or "").strip()
        communities.append(
            {
                "name": name,
                "title": text if text else f"r/{name}",
                "url": href,
                "description": "",
                "subscribers": "N/A",
            }
        )
        seen.add(name)

        if len(communities) >= max_results:
            break

    return communities


# ============================================================================
# PAGE SNAPSHOT DEBUGGING
# ============================================================================

def write_debug_snapshot(driver, file_path: str = "reddit_debug.html") -> None:
    """Save the current page HTML to a file for debugging."""
    with open(file_path, "w", encoding="utf-8") as f:
        f.write(driver.page_source)


# ============================================================================
# METADATA ENRICHMENT
# ============================================================================

def fetch_subreddit_metadata(subreddit_name: str, timeout: int = 10) -> Dict[str, str]:
    """
    Fetch authoritative community metadata from Reddit's about.json endpoint.
    Retrieves: subscribers, description, creation date, weekly visitors.
    """
    url = f"https://www.reddit.com/r/{quote_plus(subreddit_name)}/about.json"
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) RedditCommunityScraper/4.0"
    }
    request = Request(url, headers=headers)

    try:
        with urlopen(request, timeout=timeout) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except (HTTPError, URLError, TimeoutError, json.JSONDecodeError):
        return {
            "name": subreddit_name,
            "description": "N/A",
            "subscribers": "N/A",
            "weekly_visitors": "N/A",
            "created_date": "N/A",
        }

    data = payload.get("data", {})

    # Extract subscribers (integer field)
    subscribers_raw = data.get("subscribers")
    subscribers = str(subscribers_raw) if isinstance(subscribers_raw, int) else "N/A"

    # Extract weekly visitors (active accounts)
    weekly_visitors_raw = data.get("accounts_active")
    weekly_visitors = str(weekly_visitors_raw) if isinstance(weekly_visitors_raw, int) else "N/A"

    # Extract community description
    description = (data.get("public_description") or "").strip() or "N/A"

    # Extract creation date (unix timestamp)
    created_utc = data.get("created_utc")
    if created_utc:
        try:
            created_date = datetime.fromtimestamp(float(created_utc), tz=timezone.utc).strftime("%Y-%m-%d")
        except (TypeError, ValueError, OSError):
            created_date = "N/A"
    else:
        created_date = "N/A"

    return {
        "name": subreddit_name,
        "description": description,
        "subscribers": subscribers,
        "weekly_visitors": weekly_visitors,
        "created_date": created_date,
    }


# ============================================================================
# MAIN SCRAPING WORKFLOW
# ============================================================================

def scrape_communities_for_app(
    app_name: str,
    max_scrolls: int = 3,
    max_results: int = 30,
    timeout: int = 15,
    headless: bool = False,
    driver: webdriver.Chrome = None,
    skip_captcha_check: bool = False,
) -> List[Dict[str, str]]:
    """
    Scrape Reddit communities for a given app keyword.
    
    Workflow:
    1. Navigate to Reddit search page.
    2. Wait for result cards (handle captcha on first call).
    3. Scroll to load more results.
    4. Extract community names/URLs.
    5. Fetch metadata in parallel.
    
    Args:
        app_name: Keyword to search (e.g., "instagram").
        max_scrolls: Number of scroll operations.
        max_results: Max communities to return.
        timeout: Wait timeout in seconds.
        headless: If True, run Chrome without GUI.
        driver: Existing WebDriver (creates new if None).
        skip_captcha_check: If True, skip captcha (for subsequent apps).
    
    Returns:
        List of communities with name, description, subscribers, weekly_visitors, created_date.
    """
    owns_driver = driver is None
    if owns_driver:
        driver = build_chrome_driver(headless=headless)
    
    wait = WebDriverWait(driver, timeout)
    url = REDDIT_SEARCH_URL.format(query=quote_plus(app_name))

    try:
        driver.get(url)

        # Dismiss cookie dialogs (fast non-blocking check)
        for label in ("Accept all", "Accept", "I agree"):
            buttons = driver.find_elements(By.XPATH, f"//button[contains(.,'{label}')]")
            if buttons:
                try:
                    buttons[0].click()
                    break
                except WebDriverException:
                    pass

        result_selector = ", ".join(RESULT_SELECTORS)

        # Wait for search results to load
        if skip_captcha_check:
            # Skip on subsequent queries
            driver.find_elements(By.CSS_SELECTOR, result_selector)
        else:
            # First query: wait with captcha fallback
            try:
                wait.until(
                    EC.presence_of_element_located(
                        (By.CSS_SELECTOR, result_selector)
                    )
                )
            except TimeoutException:
                print("Reddit showing anti-bot verification (captcha).")
                input("Solve the captcha in the browser, then press Enter here...")
                try:
                    wait.until(
                        lambda d: len(d.find_elements(By.CSS_SELECTOR, result_selector)) > 0
                        or len(d.find_elements(By.CSS_SELECTOR, "a[href*='/r/']")) >= 5
                    )
                except TimeoutException:
                    print(f"ERROR: No results after captcha. URL: {driver.current_url}")
                    write_debug_snapshot(driver)
                    print("Saved HTML to reddit_debug.html.")
                    raise

        # Load more results by scrolling
        for _ in range(max_scrolls):
            driver.execute_script("window.scrollTo(0, document.body.scrollHeight);")
            time.sleep(0.6)

        # Extract communities
        communities = extract_communities_from_cards(driver, max_results=max_results)
        if not communities:
            communities = extract_communities_from_links(driver, max_results=max_results)

        # Enrich metadata in parallel
        print(f"  Fetching metadata for {len(communities)} communities...")
        workers = min(8, max(1, len(communities)))
        with ThreadPoolExecutor(max_workers=workers) as executor:
            futures = {
                executor.submit(fetch_subreddit_metadata, c["name"]): c["name"]
                for c in communities
            }
            metadata_by_name: Dict[str, Dict[str, str]] = {}
            for future in as_completed(futures):
                name = futures[future]
                try:
                    metadata_by_name[name] = future.result()
                except Exception as e:
                    print(f"    WARNING: Failed to fetch r/{name}: {e}")
                    metadata_by_name[name] = {
                        "name": name,
                        "description": "N/A",
                        "subscribers": "N/A",
                        "weekly_visitors": "N/A",
                        "created_date": "N/A",
                    }

        # Merge metadata into communities
        for community in communities:
            metadata = metadata_by_name.get(community["name"])
            if metadata:
                community.update(metadata)

        return communities

    finally:
        if owns_driver:
            driver.quit()


# ============================================================================
# OUTPUT FORMATTING
# ============================================================================

def print_communities(communities: List[Dict[str, str]], app_name: str) -> None:
    """Print communities in tabular format."""
    if not communities:
        print(f"  [No communities found for '{app_name}']")
        return

    print(f"\n{app_name.upper()} - Top {len(communities)} Communities")
    print("=" * 130)
    print(
        f"{'Subreddit':<20} | "
        f"{'Description':<40} | "
        f"{'Subscribers':<15} | "
        f"{'Weekly Visitors':<15} | "
        f"{'Created':<12}"
    )
    print("-" * 130)

    for c in communities:
        desc = (c.get("description") or "")[:40]
        print(
            f"{c['name']:<20} | "
            f"{desc:<40} | "
            f"{c.get('subscribers', 'N/A'):<15} | "
            f"{c.get('weekly_visitors', 'N/A'):<15} | "
            f"{c.get('created_date', 'N/A'):<12}"
        )


# ============================================================================
# MAIN ENTRY POINT
# ============================================================================

def main() -> None:
    """
    Main scraper orchestrator.
    
    - Uses predefined APP_LIST or CLI apps.
    - Manages single browser session for all apps.
    - Handles captcha on first app, skips for subsequent.
    - Prints results in tabular format.
    """
    parser = argparse.ArgumentParser(
        description="Scrape top Reddit communities for app keywords.",
        epilog="Default apps: " + ", ".join(APP_LIST),
    )
    parser.add_argument(
        "apps",
        nargs="*",
        default=APP_LIST,
        help="App keywords to scrape (if empty, uses default list)",
    )
    parser.add_argument(
        "--scrolls",
        type=int,
        default=3,
        help="Number of scrolls to load more results (default: 3)",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=TARGET_COMMUNITIES,
        help=f"Max communities per app (default: {TARGET_COMMUNITIES})",
    )
    parser.add_argument(
        "--headless",
        action="store_true",
        help="Run Chrome in headless mode",
    )
    args = parser.parse_args()

    apps_to_scrape = args.apps if args.apps else APP_LIST
    driver = None

    try:
        driver = build_chrome_driver(headless=args.headless)

        for idx, app_name in enumerate(apps_to_scrape):
            print(f"\n[{idx + 1}/{len(apps_to_scrape)}] Scraping: {app_name}")
            try:
                communities = scrape_communities_for_app(
                    app_name,
                    max_scrolls=args.scrolls,
                    max_results=args.limit,
                    headless=args.headless,
                    driver=driver,
                    skip_captcha_check=(idx > 0),  # Skip captcha for subsequent apps
                )
                print_communities(communities, app_name)

            except TimeoutException:
                print(f"ERROR: Timeout for '{app_name}'. Solve captcha on first query.")
            except WebDriverException as exc:
                print(f"ERROR: WebDriver issue for '{app_name}': {exc}")
            except Exception as exc:
                print(f"ERROR: Unexpected error for '{app_name}': {exc}")

    except WebDriverException as exc:
        print(f"FATAL: Could not launch browser. {exc}")
        return

    finally:
        if driver is not None:
            driver.quit()
            print("\n[Done] Browser closed.")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n[Cancelled] Scraper interrupted.")
    except Exception as exc:
        print(f"[Fatal Error] {exc}")
