"""
Utilities module: Browser management and DOM parsing.

Combines:
- Selenium Chrome driver creation and configuration
- DOM element extraction with fallback selectors
- Community extraction from structured and fallback page layouts
"""

import re
from typing import Dict, List

from selenium import webdriver
from selenium.common.exceptions import NoSuchElementException
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By

from config import (
    CHROME_USER_AGENT,
    CHROME_WINDOW_WIDTH,
    CHROME_WINDOW_HEIGHT,
    NAME_SELECTORS,
    SKIP_NAMES,
    RESULT_SELECTORS,
    DESCRIPTION_SELECTORS,
    SUBSCRIBERS_SELECTORS,
)


# ============================================================================
# BROWSER DRIVER MANAGEMENT
# ============================================================================

def build_chrome_driver(headless: bool = False) -> webdriver.Chrome:
    """
    Create and configure a Chrome WebDriver instance.
    
    Applies anti-detection features, window size, user agent, and optional headless mode.
    Uses Selenium Manager (bundled with Selenium 4.6+) for automatic driver resolution.
    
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
    options.add_argument(f"--window-size={CHROME_WINDOW_WIDTH},{CHROME_WINDOW_HEIGHT}")
    options.add_argument("--lang=en-US")
    options.add_argument(f"user-agent={CHROME_USER_AGENT}")
    return webdriver.Chrome(options=options)


# ============================================================================
# DOM ELEMENT EXTRACTION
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
# COMMUNITY EXTRACTION FROM PAGE DOM
# ============================================================================

def extract_communities_from_cards(driver: webdriver.Chrome, max_results: int) -> List[Dict[str, str]]:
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

        description = safe_text(card, DESCRIPTION_SELECTORS)
        subscribers = safe_text(card, SUBSCRIBERS_SELECTORS)

        communities.append({
            "name": clean_name,
            "title": name,
            "url": link,
            "description": description,
            "subscribers": subscribers or "N/A",
        })
        seen.add(clean_name)

        if len(communities) >= max_results:
            break

    return communities


def extract_communities_from_links(driver: webdriver.Chrome, max_results: int) -> List[Dict[str, str]]:
    """Fallback extraction: parse subreddit links when card wrappers unavailable."""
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
        communities.append({
            "name": name,
            "title": text if text else f"r/{name}",
            "url": href,
            "description": "",
            "subscribers": "N/A",
        })
        seen.add(name)

        if len(communities) >= max_results:
            break

    return communities
