#!/usr/bin/env python3
"""
Content Mate v2.2 — Main Entry Point
Replaces n8n entirely. Run any part of the pipeline from the command line.

Usage:
    python3 content_mate.py scrape              # Scrape X handles for new ideas
    python3 content_mate.py create              # Create video from best idea
    python3 content_mate.py create <idea_id>    # Create video from specific idea
    python3 content_mate.py publish             # Publish all "Schedule" videos
    python3 content_mate.py auto                # Full pipeline: scrape + create 5 + publish
    python3 content_mate.py status              # Show pipeline status
    python3 content_mate.py <command> --dry-run # Show what would happen, no network calls
"""

import sys
import argparse
from datetime import datetime
from config import load_config
from airtable_utils import AirtableClient


def log(msg):
    ts = datetime.now().strftime("%H:%M:%S")
    print(f"[{ts}] {msg}")


def show_status(config: dict):
    """Show current pipeline status from Airtable."""
    at = AirtableClient(config)

    statuses = ["Scripting", "Get X Video", "Voice", "Avatar",
                "Combine Videos", "Caption", "Review", "Schedule", "Published", "No"]

    log("=== Content Mate v2.2 — Pipeline Status ===")
    print()

    for status in statuses:
        records = at.search(config["table_create"], formula=f'{{Status}} = "{status}"')
        count = len(records)
        if count > 0:
            print(f"  {status:20s}: {count}")
            if status in ("Review", "Schedule") and count <= 5:
                for r in records:
                    name = r.get("fields", {}).get("Name", "?")
                    print(f"    → {name}")

    # Ideas status
    print()
    try:
        scored = at.search(config["table_ideas"], formula="{Source Score}>=5", max_records=100)
    except Exception:
        scored = []
    total = at.search(config["table_ideas"], max_records=1000)
    unprocessed = [r for r in total if not r.get("fields", {}).get("Status")]
    print(f"  Ideas total:       {len(total)}")
    if scored:
        print(f"  Ideas scored 5+:   {len(scored)}")
    print(f"  Ideas unprocessed: {len(unprocessed)}")
    print()


def cmd_scrape(config: dict):
    from scraper import run_scraper
    run_scraper(config)


def cmd_create(config: dict, idea_id: str = None):
    from creator import run_creator
    run_creator(config, idea_id)


def cmd_publish(config: dict):
    from publisher import run_publisher
    run_publisher(config)


def cmd_auto(config: dict, count: int = 5):
    """Full auto pipeline: scrape → create N videos → publish scheduled."""
    log("=== Content Mate v2.2 — Full Auto Pipeline ===")

    # Step 1: Scrape
    log("--- Step 1: Scraping ---")
    from scraper import run_scraper
    run_scraper(config)

    # Step 2: Create videos
    log(f"--- Step 2: Creating {count} videos ---")
    from creator import run_creator
    for i in range(count):
        log(f"--- Creating video {i+1}/{count} ---")
        result = run_creator(config)
        if not result:
            log(f"  No more ideas available. Created {i} videos.")
            break

    # Step 3: Publish scheduled
    log("--- Step 3: Publishing scheduled videos ---")
    from publisher import run_publisher
    run_publisher(config)

    log("=== Full Auto Pipeline Complete ===")


def main():
    parser = argparse.ArgumentParser(
        description="Content Mate v2.2 — AI Shorts Pipeline (no n8n required)",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Commands:
  scrape              Scrape X handles for new ideas
  create [idea_id]    Create video from best idea (or specific idea)
  publish             Publish all "Schedule" videos
  auto [--count N]    Full pipeline: scrape + create N + publish (default: 5)
  status              Show pipeline status

Add --dry-run to any command to print what would happen using the bundled
examples/config.example.json — no Airtable token or network access needed.
        """
    )
    parser.add_argument("command", choices=["scrape", "create", "publish", "auto", "status"],
                       help="Pipeline command to run")
    parser.add_argument("idea_id", nargs="?", default=None,
                       help="Specific idea record ID (for create command)")
    parser.add_argument("--count", type=int, default=5,
                       help="Number of videos to create in auto mode (default: 5)")
    parser.add_argument("--dry-run", action="store_true",
                       help="Print the execution plan against examples/config.example.json "
                            "without any Airtable or network calls")

    args = parser.parse_args()

    if args.dry_run:
        from dry_run import load_dry_run_config, run_dry_run
        config = load_dry_run_config()
        run_dry_run(args.command, config, idea_id=args.idea_id, count=args.count)
        return

    # Load live config (env vars → Airtable Setup table)
    try:
        config = load_config()
    except RuntimeError as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)

    if args.command == "scrape":
        cmd_scrape(config)
    elif args.command == "create":
        cmd_create(config, args.idea_id)
    elif args.command == "publish":
        cmd_publish(config)
    elif args.command == "auto":
        cmd_auto(config, args.count)
    elif args.command == "status":
        show_status(config)


if __name__ == "__main__":
    main()
