# Reddit Community Scraper

A Python scraper that extracts top Reddit communities for app keywords using Selenium, then enriches results with subreddit metadata.

## Features

- Selenium-based browsing for dynamic Reddit pages
- Manual captcha flow on first query, then reuses the same browser session
- Multi-app scraping in one run
- Parallel metadata enrichment via Reddit `about.json`
- CSV export for all scraped rows
- App list loaded from `apps.txt`

## Project Structure

```text
projectResearch/
├── apps.txt            # App keywords (one per line)
├── config.py           # Constants, selectors, timeouts, app-list loader
├── utils.py            # Chrome setup + DOM extraction helpers
├── scraper.py          # Scraping workflow, metadata fetch, table output
├── main.py             # CLI entry point + CSV export
├── requirements.txt    # Python dependencies
└── README.md           # Documentation
```

## Installation

1. Use Python 3.9+.
2. Install dependencies:

```bash
pip install -r requirements.txt
```

3. Put app names in `apps.txt` (one per line):

```text
instagram
discord
ChatGPT
```

Optional notes for `apps.txt`:
- Empty lines are ignored.
- Lines starting with `#` are treated as comments.

## Usage

### Run with apps from `apps.txt`

```bash
python main.py
```

### Run specific apps from CLI (overrides `apps.txt`)

```bash
python main.py instagram discord youtube
```

### Save CSV with a custom file name

```bash
python main.py --csv results.csv
```

### Adjust limits

```bash
python main.py --limit 50 --scrolls 5
```

### Headless mode

```bash
python main.py --headless
```

### Full help

```bash
python main.py --help
```

## CSV Output

By default, results are saved to:

```text
scrape_results.csv
```

Use `--csv` to change the output path.

### CSV Columns

- `app`
- `name`
- `title`
- `url`
- `description`
- `subscribers`
- `weekly_visitors`
- `created_date`

## How It Works

1. `main.py` loads apps from `apps.txt` (unless apps are provided via CLI).
2. A single Chrome session is created and reused.
3. For each app query:
   - Navigate to Reddit search.
   - Solve captcha manually if prompted (first query typically).
   - Extract subreddit candidates from result cards/links.
   - Enrich each subreddit using `/r/{subreddit}/about.json` in parallel.
4. Print formatted table in terminal.
5. Write all collected rows to CSV.

## Troubleshooting

### Captcha appears

- Solve it in the opened browser window.
- Press Enter in terminal after solving.
- Subsequent app queries continue in the same session.

### No results

- Try increasing scroll depth: `--scrolls 5`
- Confirm the app keyword is valid.
- Check network connectivity.

### Browser/WebDriver issues

```bash
pip install --upgrade selenium
```

## Notes

- `scrapper2.py` is a legacy file and not the main entry point.
- Use `main.py` for current workflow.

## Requirements

- Python 3.9+
- Selenium 4+
- Google Chrome installed
- Internet access

## License

MIT

---

Last updated: March 20, 2026
