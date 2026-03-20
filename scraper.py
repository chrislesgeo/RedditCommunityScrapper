"""
Scraper module: Core scraping logic, metadata enrichment, and output formatting.

Consolidates functionality from:
- Scraping orchestration and workflow
- Metadata fetching from Reddit API
- Result formatting and tabular display
"""

import json
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from typing import Dict, List
from urllib.error import HTTPError, URLError
from urllib.parse import quote_plus
from urllib.request import Request, urlopen

from selenium import webdriver
from selenium.common.exceptions import TimeoutException, WebDriverException
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait

from config import (
    REDDIT_SEARCH_URL,
    REDDIT_ABOUT_JSON_URL,
    RESULT_SELECTORS,
    DEFAULT_MAX_SCROLLS,
    DEFAULT_TIMEOUT,
    DEFAULT_METADATA_TIMEOUT,
    MAX_METADATA_WORKERS,
    SCROLL_DELAY,
    DEBUG_HTML_PATH,
    TABLE_WIDTH,
    SUBREDDIT_COL_WIDTH,
    DESCRIPTION_COL_WIDTH,
    SUBSCRIBERS_COL_WIDTH,
    WEEKLY_VISITORS_COL_WIDTH,
    CREATED_COL_WIDTH,
)
from utils import (
    build_chrome_driver,
    extract_communities_from_cards,
    extract_communities_from_links,
)


# ============================================================================
# METADATA ENRICHMENT
# ============================================================================

def fetch_subreddit_metadata(subreddit_name: str, timeout: int = DEFAULT_METADATA_TIMEOUT) -> Dict[str, str]:
    """
    Fetch authoritative community metadata from Reddit's about.json endpoint.
    
    Retrieves:
    - Subscriber count (accurate integer)
    - Public description (from subreddit profile)
    - Creation date (unix timestamp converted to YYYY-MM-DD)
    - Weekly visitors (accounts_active field)
    
    Gracefully falls back to "N/A" on any error (network, timeout, malformed JSON).
    
    Args:
        subreddit_name: Name of the subreddit (without 'r/').
        timeout: HTTP request timeout in seconds.
    
    Returns:
        Dict with keys: name, description, subscribers, weekly_visitors, created_date.
        All values are strings; "N/A" on missing/error.
    """
    url = REDDIT_ABOUT_JSON_URL.format(subreddit=quote_plus(subreddit_name))
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) RedditCommunityScraper/4.0"
    }
    request = Request(url, headers=headers)

    try:
        with urlopen(request, timeout=timeout) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except (HTTPError, URLError, TimeoutError, json.JSONDecodeError, Exception):
        # Network error, timeout, or malformed JSON
        return {
            "name": subreddit_name,
            "description": "N/A",
            "subscribers": "N/A",
            "weekly_visitors": "N/A",
            "created_date": "N/A",
        }

    data = payload.get("data", {})

    # Extract and format subscribers (integer)
    subscribers_raw = data.get("subscribers")
    subscribers = str(subscribers_raw) if isinstance(subscribers_raw, int) else "N/A"

    # Extract and format weekly visitors (accounts_active)
    weekly_visitors_raw = data.get("accounts_active")
    weekly_visitors = str(weekly_visitors_raw) if isinstance(weekly_visitors_raw, int) else "N/A"

    # Extract and format description
    description = (data.get("public_description") or "").strip() or "N/A"

    # Extract and format creation date (created_utc is unix timestamp)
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
# OUTPUT FORMATTING
# ============================================================================

def print_communities(communities: List[Dict[str, str]], app_name: str) -> None:
    """
    Print communities in a formatted table.
    
    Columns:
    - Subreddit: community name
    - Description: quoted from subreddit profile (truncated)
    - Subscribers: subscriber count
    - Weekly Visitors: active accounts
    - Created: creation date (YYYY-MM-DD)
    
    Args:
        communities: List of community dicts (output from scraper).
        app_name: App keyword being scraped (for header).
    """
    if not communities:
        print(f"  [No communities found for '{app_name}']")
        return

    print(f"\n{app_name.upper()} - Top {len(communities)} Communities")
    print("=" * TABLE_WIDTH)
    
    # Header row
    print(
        f"{'Subreddit':<{SUBREDDIT_COL_WIDTH}} | "
        f"{'Description':<{DESCRIPTION_COL_WIDTH}} | "
        f"{'Subscribers':<{SUBSCRIBERS_COL_WIDTH}} | "
        f"{'Weekly Visitors':<{WEEKLY_VISITORS_COL_WIDTH}} | "
        f"{'Created':<{CREATED_COL_WIDTH}}"
    )
    print("-" * TABLE_WIDTH)

    # Data rows
    for c in communities:
        # Truncate description to column width
        desc = (c.get("description") or "")[:DESCRIPTION_COL_WIDTH]
        
        print(
            f"{c['name']:<{SUBREDDIT_COL_WIDTH}} | "
            f"{desc:<{DESCRIPTION_COL_WIDTH}} | "
            f"{c.get('subscribers', 'N/A'):<{SUBSCRIBERS_COL_WIDTH}} | "
            f"{c.get('weekly_visitors', 'N/A'):<{WEEKLY_VISITORS_COL_WIDTH}} | "
            f"{c.get('created_date', 'N/A'):<{CREATED_COL_WIDTH}}"
        )


# ============================================================================
# DEBUGGING UTILITIES
# ============================================================================

def _write_debug_snapshot(driver: webdriver.Chrome, file_path: str = DEBUG_HTML_PATH) -> None:
    """Save the current page HTML to a file for debugging."""
    try:
        with open(file_path, "w", encoding="utf-8") as f:
            f.write(driver.page_source)
    except Exception as e:
        print(f"WARNING: Could not save debug HTML: {e}")


# ============================================================================
# MAIN SCRAPING WORKFLOW
# ============================================================================

def scrape_communities_for_app(
    app_name: str,
    max_scrolls: int = DEFAULT_MAX_SCROLLS,
    max_results: int = 30,
    timeout: int = DEFAULT_TIMEOUT,
    headless: bool = False,
    driver: webdriver.Chrome = None,
    skip_captcha_check: bool = False,
) -> List[Dict[str, str]]:
    """
    Scrape Reddit communities for a given app keyword from www.reddit.com/search.
    
    Workflow:
    1. Navigate to Reddit search page.
    2. Wait for result cards to load (with optional captcha pause on first call).
    3. Scroll to load additional results.
    4. Extract community names/URLs from page DOM.
    5. Enrich with metadata (subscribers, description, dates, weekly visitors) in parallel.
    
    Args:
        app_name: Keyword to search (e.g., "instagram", "discord").
        max_scrolls: Number of scroll operations to load more results (default 3).
        max_results: Maximum communities to return per app (default 30).
        timeout: Selenium wait timeout in seconds (default 15).
        headless: If True, run Chrome without GUI.
        driver: Existing WebDriver instance (reuses to keep browser open).
                If None, creates new driver and closes it after scraping.
        skip_captcha_check: If True, skip captcha check. Use for subsequent apps
                           after first app has solved captcha.
    
    Returns:
        List of community dicts with keys:
        - name: subreddit name
        - title: display title (e.g., "r/instagram")
        - url: subreddit URL
        - description: short description from page DOM
        - subscribers: subscriber count (placeholder, replaced by metadata)
        - created_date: subreddit creation date (YYYY-MM-DD)
        - weekly_visitors: active accounts (N/A if unavailable)
    
    Raises:
        TimeoutException: If results don't load (likely captcha challenge).
        WebDriverException: If browser crashes or WebDriver issue.
    """
    owns_driver = driver is None
    if owns_driver:
        driver = build_chrome_driver(headless=headless)
    
    wait = WebDriverWait(driver, timeout)
    url = REDDIT_SEARCH_URL.format(query=quote_plus(app_name))

    try:
        # Navigate to search page
        driver.get(url)

        # Dismiss cookie/consent dialogs (fast non-blocking check)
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
            # Subsequent app queries: skip captcha check, proceed immediately
            driver.find_elements(By.CSS_SELECTOR, result_selector)
        else:
            # First query: wait for results, pause for captcha if needed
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
                    # After captcha solved, wait for either cards or enough links
                    wait.until(
                        lambda d: len(d.find_elements(By.CSS_SELECTOR, result_selector)) > 0
                        or len(d.find_elements(By.CSS_SELECTOR, "a[href*='/r/']")) >= 5
                    )
                except TimeoutException:
                    print(f"ERROR: No results loaded after captcha.")
                    print(f"  URL: {driver.current_url}")
                    print(f"  Title: {driver.title}")
                    _write_debug_snapshot(driver)
                    print(f"  Saved HTML to {DEBUG_HTML_PATH}")
                    raise

        # Load more results by scrolling
        for _ in range(max_scrolls):
            driver.execute_script("window.scrollTo(0, document.body.scrollHeight);")
            time.sleep(SCROLL_DELAY)

        # Extract communities from DOM
        communities = extract_communities_from_cards(driver, max_results=max_results)
        if not communities:
            # Fallback: simple link extraction if card layout unavailable
            communities = extract_communities_from_links(driver, max_results=max_results)

        if not communities:
            return []

        # Enrich metadata in parallel for speed
        print(f"  Fetching metadata for {len(communities)} communities...")
        workers = min(MAX_METADATA_WORKERS, len(communities))
        
        with ThreadPoolExecutor(max_workers=workers) as executor:
            # Submit all metadata requests
            futures = {
                executor.submit(fetch_subreddit_metadata, c["name"], DEFAULT_METADATA_TIMEOUT): c["name"]
                for c in communities
            }
            
            # Collect results as they complete
            metadata_by_name: Dict[str, Dict[str, str]] = {}
            for future in as_completed(futures):
                name = futures[future]
                try:
                    metadata_by_name[name] = future.result()
                except Exception as e:
                    print(f"    WARNING: Failed to fetch metadata for r/{name}: {e}")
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
