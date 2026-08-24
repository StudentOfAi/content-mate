#!/usr/bin/env python3
"""
Content Mate v2.2 — Config Module
Reads runtime configuration from the Airtable Setup table.

Only three settings are needed locally (environment variables, or a .env
file in the project root):

    AIRTABLE_PERSONAL_ACCESS_TOKEN  Airtable PAT with access to your base
    AIRTABLE_BASE_ID                Base that contains the Setup table
    AIRTABLE_SETUP_TABLE_ID         Table ID of the Setup table

Everything else (API keys, table IDs, publishing account IDs) is read
from the Setup table itself. See README.md for the full schema.
"""

import json
import os
import ssl
import certifi
from urllib.request import Request, urlopen
from pathlib import Path

SSL_CTX = ssl.create_default_context(cafile=certifi.where())
PROJECT_DIR = Path(__file__).resolve().parent
VIDEOS_DIR = PROJECT_DIR / "videos"
VIDEOS_DIR.mkdir(exist_ok=True)

REQUIRED_ENV_VARS = (
    "AIRTABLE_PERSONAL_ACCESS_TOKEN",
    "AIRTABLE_BASE_ID",
    "AIRTABLE_SETUP_TABLE_ID",
)


def _read_dotenv(env_path: Path) -> dict:
    """Parse simple KEY=VALUE lines from a .env file."""
    values = {}
    if not env_path.exists():
        return values
    with open(env_path) as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, _, value = line.partition("=")
            values[key.strip()] = value.strip()
    return values


def get_settings() -> dict:
    """Resolve required settings from the environment (or ./.env).

    Returns {"token", "base_id", "setup_table_id"}.
    Fails fast with a clear error listing every missing variable.
    """
    dotenv = _read_dotenv(PROJECT_DIR / ".env")
    resolved = {name: os.environ.get(name) or dotenv.get(name) for name in REQUIRED_ENV_VARS}
    missing = [name for name, value in resolved.items() if not value]
    if missing:
        raise RuntimeError(
            "Missing required configuration: " + ", ".join(missing) + ".\n"
            "Set these as environment variables or in a .env file in the "
            "project root:\n"
            "  AIRTABLE_PERSONAL_ACCESS_TOKEN  (your Airtable PAT)\n"
            "  AIRTABLE_BASE_ID                (e.g. appXXXXXXXXXXXXXX)\n"
            "  AIRTABLE_SETUP_TABLE_ID         (e.g. tblXXXXXXXXXXXXXX)\n"
            "See README.md for details, or try the no-network demo:\n"
            "  python3 content_mate.py status --dry-run"
        )
    return {
        "token": resolved["AIRTABLE_PERSONAL_ACCESS_TOKEN"],
        "base_id": resolved["AIRTABLE_BASE_ID"],
        "setup_table_id": resolved["AIRTABLE_SETUP_TABLE_ID"],
    }


def _api_get(url, headers=None):
    req = Request(url, headers=headers or {})
    resp = urlopen(req, context=SSL_CTX)
    return json.loads(resp.read())


def _api_request(url, data=None, method="GET", headers=None):
    h = headers or {}
    body = None
    if data is not None:
        body = json.dumps(data).encode()
        h["Content-Type"] = "application/json"
    req = Request(url, data=body, headers=h, method=method)
    resp = urlopen(req, context=SSL_CTX)
    return json.loads(resp.read())


def build_config(fields: dict, airtable_token: str, default_base_id: str) -> dict:
    """Map raw Setup-table field names to the flat config dict the
    pipeline modules consume. Shared by the live loader and dry-run mode."""
    return {
        # Airtable
        "airtable_token": airtable_token,
        "base_id": fields.get("Airtable Base ID", default_base_id),
        "table_create": fields.get("Table Create ID", ""),
        "table_ideas": fields.get("Table Ideas ID", ""),
        "table_x": fields.get("Table X ID", ""),
        "table_avatars": fields.get("Table Avatars ID", ""),
        "table_music": fields.get("Table Music ID", ""),

        # API Keys
        "twitter_api_key": fields.get("TwitterAPI Key", ""),
        "openai_api_key": fields.get("OpenAI API Key", ""),
        "elevenlabs_api_key": fields.get("ElevenLabs API Key", ""),
        "replicate_api_token": fields.get("Replicate API Token", ""),
        "blotato_api_key": fields.get("Blotato API Key", ""),
        "google_drive_folder_id": fields.get("Google Drive Folder ID", ""),

        # Blotato Account IDs
        "youtube_account_id": fields.get("YouTube Account ID", ""),
        "instagram_account_id": fields.get("Instagram Account ID", ""),
        "tiktok_account_id": fields.get("TikTok Account ID", ""),
        "facebook_account_id": fields.get("Facebook Account ID", ""),
        "x_account_id": fields.get("X Account ID", ""),
        "pinterest_account_id": fields.get("Pinterest Account ID", ""),
        "pinterest_board_id": fields.get("Pinterest Board ID", ""),
        "linkedin_account_id": fields.get("Linkedin Account ID", ""),
        "bluesky_account_id": fields.get("Bluesky Account ID", ""),
        "threads_account_id": fields.get("Threads Account ID", ""),

        # Telegram
        "telegram_token": fields.get("Telegram Access Token", ""),
        "telegram_chat_id": fields.get("Telegram Chat ID", ""),

        # Local paths
        "videos_dir": str(VIDEOS_DIR),
    }


def load_config(settings: dict = None) -> dict:
    """Load config from the Airtable Setup table (first Active record)."""
    settings = settings or get_settings()
    url = (
        f"https://api.airtable.com/v0/{settings['base_id']}"
        f"/{settings['setup_table_id']}?filterByFormula={{Active}}"
    )
    data = _api_get(url, {"Authorization": f"Bearer {settings['token']}"})
    records = data.get("records", [])
    if not records:
        raise RuntimeError(
            "No active config found in the Setup table. Make sure exactly "
            "one record has the Active checkbox checked."
        )
    fields = records[0].get("fields", {})
    return build_config(fields, settings["token"], settings["base_id"])
