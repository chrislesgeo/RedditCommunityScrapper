"""
Reddit Community Scraper - Main Entry Point
=============================================

Orchestrates the complete scraping workflow:
- Parses CLI arguments
- Manages a single browser session across multiple apps
- Handles captcha on first app, skips for subsequent apps
- Displays results in tabular format

Usage:
    python main.py                              # Uses default apps from apps.txt
    python main.py instagram discord youtube    # Scrape specific apps
    python main.py --limit 50 --scrolls 5       # Customize limits
    python main.py --headless                   # Run without GUI
"""

import argparse
import csv
import sys
from typing import List

from selenium.common.exceptions import TimeoutException, WebDriverException

from config import load_app_list, TARGET_COMMUNITIES, DEFAULT_MAX_SCROLLS
from utils import build_chrome_driver
from scraper import scrape_communities_for_app, print_communities


def write_results_csv(rows: List[dict], csv_path: str) -> None:
    """Write scraped community rows to a CSV file."""
    fieldnames = [
        "app",
        "name",
        "title",
        "url",
        "description",
        "subscribers",
        "weekly_visitors",
        "created_date",
    ]
    with open(csv_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow({k: row.get(k, "") for k in fieldnames})


def main() -> None:
    """
    Main scraper orchestrator.
    
    - Creates a single Chrome instance
    - Scrapes each app sequentially using the same browser
    - Only prompts for captcha on first app
    - Displays results in formatted tables
    """
    default_apps = load_app_list()

    parser = argparse.ArgumentParser(
        description="Scrape top Reddit communities for app keywords.",
        epilog="Default apps from apps.txt: " + ", ".join(default_apps),
    )
    parser.add_argument(
        "apps",
        nargs="*",
        default=[],
        help="App keywords to scrape (if empty, uses apps.txt)",
    )
    parser.add_argument(
        "--scrolls",
        type=int,
        default=DEFAULT_MAX_SCROLLS,
        help=f"Number of scrolls to load more results (default: {DEFAULT_MAX_SCROLLS})",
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
        help="Run Chrome in headless mode (no GUI)",
    )
    parser.add_argument(
        "--csv",
        default="scrape_results.csv",
        help="Output CSV file path (default: scrape_results.csv)",
    )
    args = parser.parse_args()

    # Determine which apps to scrape
    apps_to_scrape = args.apps if args.apps else default_apps
    
    if not apps_to_scrape:
        print("ERROR: No apps specified. Add apps to apps.txt or pass as CLI arguments.")
        sys.exit(1)

    driver = None
    successes = 0
    failures = 0
    all_rows: List[dict] = []

    try:
        # Create single browser instance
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

                for community in communities:
                    all_rows.append(
                        {
                            "app": app_name,
                            "name": community.get("name", ""),
                            "title": community.get("title", ""),
                            "url": community.get("url", ""),
                            "description": community.get("description", ""),
                            "subscribers": community.get("subscribers", ""),
                            "weekly_visitors": community.get("weekly_visitors", ""),
                            "created_date": community.get("created_date", ""),
                        }
                    )
                
                if communities:
                    successes += 1
                else:
                    failures += 1

            except TimeoutException:
                print(f"  ERROR: Timeout waiting for results ('{app_name}')")
                print("  Possible causes:")
                print("  - Reddit blocked the request (try again later)")
                print("  - Captcha not solved in time (increase timeout)")
                print("  - Network connection issue")
                failures += 1
                
            except WebDriverException as e:
                print(f"  ERROR: Browser issue ('{app_name}'): {e}")
                print("  Skipping to next app...")
                failures += 1
                driver.quit()
                driver = build_chrome_driver(headless=args.headless)
                
            except Exception as e:
                print(f"  ERROR: Unexpected error ('{app_name}'): {e}")
                failures += 1

    except KeyboardInterrupt:
        print("\n\nInterrupted by user.")
        sys.exit(0)
        
    except Exception as e:
        print(f"FATAL ERROR: {e}")
        sys.exit(1)
        
    finally:
        if driver:
            driver.quit()

    # Final summary
    write_results_csv(all_rows, args.csv)

    print("\n" + "=" * 60)
    print(f"SUMMARY: {successes} successful, {failures} failed")
    print(f"CSV saved: {args.csv} ({len(all_rows)} rows)")
    print("=" * 60)
    
    sys.exit(0 if failures == 0 else 1)


if __name__ == "__main__":
    main()
