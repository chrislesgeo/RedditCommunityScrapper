"""
Configuration module for Reddit Community Scraper.

Contains all configurable constants: app lists, URLs, CSS selectors, timeouts.
Modify this file to customize scraper behavior.
"""

from pathlib import Path
from typing import List

# ============================================================================
# APP LIST (Add or remove apps in apps.txt)
# ============================================================================

APP_LIST_FILE = "apps.txt"

# Used when apps.txt does not exist or is empty.
FALLBACK_APP_LIST = [
    "instagram",
    "discord",
]


def load_app_list(file_path: str = APP_LIST_FILE) -> List[str]:
    """Load app names from a text file (one app per line)."""
    path = Path(file_path)
    if not path.exists():
        return FALLBACK_APP_LIST.copy()

    apps: List[str] = []
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        apps.append(line)

    # Keep order while removing duplicates.
    deduped = list(dict.fromkeys(apps))
    return deduped if deduped else FALLBACK_APP_LIST.copy()

# ============================================================================
# SCRAPING DEFAULTS
# ============================================================================

TARGET_COMMUNITIES = 30  # Default number of communities to extract per app
DEFAULT_MAX_SCROLLS = 3  # Default number of scrolls to load more results
DEFAULT_TIMEOUT = 15    # Selenium wait timeout in seconds
DEFAULT_METADATA_TIMEOUT = 10  # Timeout for metadata API calls in seconds

# ============================================================================
# REDDIT ENDPOINTS & SELECTORS
# ============================================================================

REDDIT_SEARCH_URL = "https://www.reddit.com/search/?q={query}&type=communities"
REDDIT_ABOUT_JSON_URL = "https://www.reddit.com/r/{subreddit}/about.json"

# CSS selectors for result cards (tried in order for flexibility)
RESULT_SELECTORS = [
    "div[data-testid='subreddit-result']",
    "faceplate-search-result",
    "shreddit-post",
]

# CSS selectors for subreddit name/link (tried in order)
NAME_SELECTORS = [
    "a[data-testid='subreddit-name']",
    "a[href*='/r/']",
]

# Description selectors (tried in order)
DESCRIPTION_SELECTORS = [
    "p[data-testid='subreddit-description']",
    "div[data-testid='subreddit-description']",
]

# Subscriber count selectors (tried in order)
SUBSCRIBERS_SELECTORS = [
    "span[data-testid='subscribers']",
    "faceplate-number",
]

# Non-community navigation pages to skip during extraction
SKIP_NAMES = {"popular", "all", "random", "mod", "settings"}

# ============================================================================
# BROWSER CONFIGURATION
# ============================================================================

CHROME_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
)

# Chrome window size (affects layout, some sites responsive)
CHROME_WINDOW_WIDTH = 1920
CHROME_WINDOW_HEIGHT = 1080

# Scroll delay between pagination loads (seconds)
SCROLL_DELAY = 0.6

# ============================================================================
# THREADING & PARALLELIZATION
# ============================================================================

MAX_METADATA_WORKERS = 8  # Max parallel threads for metadata fetching

# ============================================================================
# OUTPUT & FORMATTING
# ============================================================================

DEBUG_HTML_PATH = "reddit_debug.html"  # File to save HTML on errors

# Table display widths
TABLE_WIDTH = 130
SUBREDDIT_COL_WIDTH = 20
DESCRIPTION_COL_WIDTH = 40
SUBSCRIBERS_COL_WIDTH = 15
WEEKLY_VISITORS_COL_WIDTH = 15
CREATED_COL_WIDTH = 12
