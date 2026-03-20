# Reddit Community Scraper

A modular Python scraper that extracts top communities from Reddit search results for app keywords.

## Features

- **Selenium-based** browsing to handle dynamic JS rendering
- **Automatic anti-bot handling** - pauses for captcha on first query, then continues
- **Single browser session** - reuses same window across multiple apps
- **Parallel metadata enrichment** - fetches subscriber counts, descriptions, dates, weekly visitors in parallel
- **Modular architecture** - separate concerns in different files for easy maintenance and extension

## Project Structure

```
projectResearch/
├── config.py           # Configuration: APP_LIST, URLs, CSS selectors, timeouts
├── browser_manager.py  # Selenium Chrome driver creation and setup
├── dom_helpers.py      # DOM parsing utilities (safe text/href extraction)
├── metadata.py         # Fetches subreddit metadata from about.json API
├── scraper.py          # Main scraping logic and workflow orchestration
├── output.py           # Formatted table output and display
├── main.py             # CLI entry point and orchestrator
├── __init__.py         # Package initialization
├── requirements.txt    # Python dependencies
├── README.md           # This file
└── scrapper2.py        # Legacy monolithic version (deprecated)
```

## Installation

1. **Python 3.9+** required

2. **Install dependencies**:
   ```bash
   pip install -r requirements.txt
   ```

3. **Customize apps** (optional):
   Edit `config.py` and modify `APP_LIST`:
   ```python
   APP_LIST = [
       "instagram",
       "discord",
       "python",        # Add more here
       "gaming",
   ]
   ```

## Usage

### Basic - Use default apps from config
```bash
python main.py
```

### Specific apps
```bash
python main.py instagram discord youtube
```

### Custom limits and options
```bash
python main.py linkedin github --limit 50 --scrolls 5
```

### Headless mode (no visible browser)
```bash
python main.py --headless
```

### Full help
```bash
python main.py --help
```

## How It Works

1. **Configuration** (`config.py`)
   - Defines APP_LIST, CSS selectors, URLs, timeouts
   - Edit this file to customize scraper behavior

2. **Browser Management** (`browser_manager.py`)
   - Creates Chrome WebDriver with anti-detection features
   - Configures window size, user agent, headless mode

3. **DOM Parsing** (`dom_helpers.py`)
   - Extracts community names, URLs, descriptions from page
   - Uses fallback selectors for robustness

4. **Metadata Enrichment** (`metadata.py`)
   - Calls Reddit's `/r/{subreddit}/about.json` API
   - Fetches accurate subscriber counts, creation dates, weekly visitors
   - Parallelized for speed

5. **Scraping Orchestration** (`scraper.py`)
   - Navigates to Reddit search page
   - Handles captcha (pauses on first app, skips for subsequent)
   - Scrolls to load more results
   - Extracts and enriches data

6. **Output Formatting** (`output.py`)
   - Displays results in aligned table format
   - Columns: Subreddit | Description | Subscribers | Weekly Visitors | Created

7. **Main Entry Point** (`main.py`)
   - Parses CLI arguments
   - Manages single browser instance across all apps
   - Handles errors gracefully

## Output Example

```
INSTAGRAM - Top 10 Communities
=====================================================================
Subreddit            | Description                  | Subscribers | Weekly Visitors | Created   
---------------------------------------------------------------------
Instagram            | The un-official subreddit... | 1034549     | N/A             | 2011-03-30
InstagramMarketing   | All things White Hat...      | 328497      | N/A             | 2017-02-08
ExposingInstagramLife| The best tips and tools...   | 12865       | N/A             | 2018-12-30
```

## Data Fields

Each community contains:

- **name** - Subreddit name (e.g., "instagram")
- **title** - Full title (e.g., "r/instagram")
- **url** - Reddit URL
- **description** - Community description
- **subscribers** - Subscriber count
- **weekly_visitors** - Active accounts last week
- **created_date** - Creation date (YYYY-MM-DD format)

## Troubleshooting

### "Captcha challenge" appears
- Solve it in the browser window that opens
- Press Enter in terminal when done
- Subsequent apps will continue automatically

### "No results found"
- Check your internet connection
- Verify the app name is correct
- Try with `--scrolls 5` to load more results

### Chrome driver errors
```bash
pip install --upgrade selenium webdriver-manager
```

### Performance tips
- Start with `--limit 10` to test
- Use `--headless` for faster execution
- `--scrolls 3` is usually sufficient

## Extending the Scraper

### Add a new app
Edit `config.py`:
```python
APP_LIST = [
    "instagram",
    "discord",
    "my_new_app",  # Add here
]
```

Then run:
```bash
python main.py
```

### Modify CSS selectors
If Reddit's DOM changes, update selectors in `config.py`:
```python
RESULT_SELECTORS = [
    "div.new-selector",    # Add new selector here
    "div[data-testid='subreddit-result']",
    "faceplate-search-result",
]
```

### Add custom metadata fields
Edit `metadata.py` and add to `fetch_subreddit_metadata()` return dict.

## Requirements

- Python 3.9+
- Selenium 4.0+
- Google Chrome browser installed
- Internet connection
- Reddit accessible (not blocked)

## Known Limitations

- Reddit may show "prove you're human" captcha on first request (requires manual interaction)
- Weekly visitor data shows "N/A" for some subreddits (Reddit API limitation)
- Headless mode cannot interact with captcha (use headed mode for first run)

## License

MIT

## Author

Chris

---

**Last Updated**: March 20, 2026
