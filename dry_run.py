#!/usr/bin/env python3
"""
Content Mate v2.2 — Dry-Run Mode
Exercises the pipeline logic against a bundled local JSON config
(examples/config.example.json) with NO Airtable or network calls.
Prints what each command WOULD do with the resolved configuration.
"""

import json
from pathlib import Path
from config import build_config

EXAMPLE_CONFIG = Path(__file__).resolve().parent / "examples" / "config.example.json"


def load_dry_run_config(path: Path = EXAMPLE_CONFIG) -> dict:
    """Load Setup-table fields from a local JSON file and run them through
    the same field mapping used for the live Airtable Setup table."""
    if not path.exists():
        raise RuntimeError(f"Dry-run config not found: {path}")
    with open(path) as f:
        fields = json.load(f)
    if not isinstance(fields, dict):
        raise RuntimeError(f"Dry-run config must be a JSON object: {path}")
    return build_config(fields, airtable_token="pat_DRY_RUN", default_base_id="appDRYRUN0000000")


def _p(msg: str):
    print(f"  [dry-run] {msg}")


def _keys_summary(config: dict) -> str:
    keys = {
        "TwitterAPI": config["twitter_api_key"],
        "OpenAI": config["openai_api_key"],
        "ElevenLabs": config["elevenlabs_api_key"],
        "Replicate": config["replicate_api_token"],
        "Blotato": config["blotato_api_key"],
    }
    return ", ".join(f"{name}={'set' if val else 'MISSING'}" for name, val in keys.items())


def _dry_scrape(config: dict):
    print("\nscrape — pull video tweets into the Ideas table")
    _p(f"Read X handles from table {config['table_x']} (base {config['base_id']})")
    _p("For each handle: search TwitterAPI.io for tweets with videos from the last 4 days")
    _p(f"Dedupe against existing Link values in Ideas table {config['table_ideas']}")
    _p("Create one Idea record per new video tweet (Name, Link, Date, Text, Views, ...)")
    _p("Delete any duplicate Ideas by Link")


def _dry_create(config: dict, idea_id: str = None):
    print("\ncreate — turn the best Idea into a captioned 9:16 short")
    if idea_id:
        _p(f"Fetch specific Idea record {idea_id} from table {config['table_ideas']}")
    else:
        _p(f"Pick highest-scoring unprocessed Idea from table {config['table_ideas']}")
    _p("Fetch the source tweet via TwitterAPI.io and download its video (curl)")
    _p("Research the topic with OpenAI (gpt-4o-mini-search-preview) and write a script")
    _p("Generate voiceover with ElevenLabs (eleven_multilingual_v2)")
    _p(f"Lip-sync an avatar from table {config['table_avatars']} via Replicate")
    _p("Combine avatar + source video, convert to 9:16, add music + overlay (ffmpeg)")
    _p("Transcribe with ElevenLabs and burn word-level captions (ffmpeg)")
    _p(f"Track progress in Create table {config['table_create']}: "
       "Scripting → Voice → Avatar → Combine Videos → Caption → Review")


def _dry_publish(config: dict):
    print("\npublish — push every 'Schedule' video to social platforms")
    _p(f"Find records with Status='Schedule' in Create table {config['table_create']}")
    _p("Generate per-platform captions with OpenAI (gpt-4.1-mini)")
    _p("Upload the captioned video to Blotato media storage")
    platforms = [
        ("YouTube", config["youtube_account_id"]),
        ("TikTok", config["tiktok_account_id"]),
        ("Instagram", config["instagram_account_id"]),
        ("Facebook", config["facebook_account_id"]),
        ("X", config["x_account_id"]),
        ("LinkedIn", config["linkedin_account_id"]),
        ("Pinterest", config["pinterest_account_id"]),
        ("Bluesky", config["bluesky_account_id"]),
        ("Threads", config["threads_account_id"]),
    ]
    configured = [name for name, acct in platforms if acct]
    skipped = [name for name, acct in platforms if not acct]
    _p(f"Schedule to configured platforms: {', '.join(configured) or '(none)'}")
    if skipped:
        _p(f"Skip platforms with no account ID: {', '.join(skipped)}")
    if config["telegram_token"]:
        _p("Send a Telegram notification with the publish summary")
    _p("Mark each record Status='Published'")


def _dry_status(config: dict):
    print("\nstatus — pipeline overview")
    _p(f"Count Create records ({config['table_create']}) per Status: "
       "Scripting, Get X Video, Voice, Avatar, Combine Videos, Caption, "
       "Review, Schedule, Published, No")
    _p(f"Count Ideas ({config['table_ideas']}): total, scored 5+, unprocessed")


def run_dry_run(command: str, config: dict, idea_id: str = None, count: int = 5):
    """Print the execution plan for a command without touching the network."""
    print(f"=== Content Mate — DRY RUN ({command}) ===")
    print(f"Config source: {EXAMPLE_CONFIG.relative_to(Path.cwd()) if EXAMPLE_CONFIG.is_relative_to(Path.cwd()) else EXAMPLE_CONFIG}")
    print(f"No Airtable or network calls will be made.")
    print(f"API keys in example config: {_keys_summary(config)}")

    if command == "scrape":
        _dry_scrape(config)
    elif command == "create":
        _dry_create(config, idea_id)
    elif command == "publish":
        _dry_publish(config)
    elif command == "status":
        _dry_status(config)
    elif command == "auto":
        print(f"\nauto — full pipeline: scrape → create x{count} → publish")
        _dry_scrape(config)
        _dry_create(config)
        if count > 1:
            _p(f"(repeat create for up to {count} videos, stopping when Ideas run out)")
        _dry_publish(config)

    print("\n=== DRY RUN complete — nothing was scraped, created, or published ===")
