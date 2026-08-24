# Content Mate

An end-to-end content-automation pipeline that replaces n8n workflows with a single Python CLI. It scrapes video tweets from X, turns the best ones into captioned 9:16 shorts (script → voiceover → lip-synced avatar → music → burned captions), and schedules them across up to nine social platforms — with all runtime configuration living in one Airtable "Setup" table.

```mermaid
flowchart LR
    A[Airtable Setup table\nconfig + API keys] --> B[scrape\nX handles → Ideas]
    B --> C[create\nIdea → captioned 9:16 short]
    C --> D[publish\nSchedule → social platforms]
    B -.-> AT[(Airtable\nIdeas / Create tables)]
    C -.-> AT
    D -.-> AT
```

## Try It in 30 Seconds (no accounts needed)

Dry-run mode exercises the pipeline logic against a bundled example config (`examples/config.example.json`) and prints exactly what each command would do — no Airtable token, no network calls:

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python3 content_mate.py auto --dry-run
```

`--dry-run` works on every command (`scrape`, `create`, `publish`, `auto`, `status`).

## Prerequisites

To run the pipeline for real you need:

1. **Python 3.9+** and `pip install -r requirements.txt`
2. **ffmpeg** and **curl** on your PATH (video processing and API calls shell out to them)
   - macOS: `brew install ffmpeg` (curl ships with the OS)
   - Debian/Ubuntu: `apt install ffmpeg curl`
3. **An Airtable base** with a Setup table plus the data tables described below, and a [personal access token](https://airtable.com/create/tokens) with `data.records:read` and `data.records:write` scopes for that base
4. **Third-party API accounts**, whose keys go in the Setup table (not in code):
   - [TwitterAPI.io](https://twitterapi.io) — tweet search and lookup
   - OpenAI — research, script writing, captions
   - ElevenLabs — voiceover and transcription
   - Replicate — avatar lip-sync
   - Blotato — cross-platform publishing
   - Telegram bot (optional) — publish notifications

## Configuration

Only three settings live on your machine — everything else is read from the Airtable Setup table. Set them as environment variables or in a `.env` file in the project root:

```bash
# .env  (values below are examples — use your own base and table IDs)
AIRTABLE_PERSONAL_ACCESS_TOKEN=pat_xxxxxxxxxxxx
AIRTABLE_BASE_ID=app6WxflNXVKtRJBz
AIRTABLE_SETUP_TABLE_ID=tblcLYW2ffvj8IMa0
```

If any of the three is missing, the CLI fails fast and tells you which ones to set.

## Airtable Schema

### Setup table

The pipeline reads the **first record with the `Active` checkbox checked**. Fields:

| Field | Purpose |
|---|---|
| `Active` | Checkbox — marks the config record to use |
| `Airtable Base ID` | Base holding the data tables (defaults to the Setup table's base) |
| `Table Create ID` | Table tracking video production (`tbl...`) |
| `Table Ideas ID` | Table of scraped content ideas |
| `Table X ID` | Table of X handles to scrape |
| `Table Avatars ID` | Table of avatar videos for lip-sync |
| `Table Music ID` | Table of background-music tracks |
| `TwitterAPI Key` | TwitterAPI.io API key |
| `OpenAI API Key` | OpenAI API key |
| `ElevenLabs API Key` | ElevenLabs API key |
| `Replicate API Token` | Replicate API token |
| `Blotato API Key` | Blotato API key |
| `Google Drive Folder ID` | Drive folder for finished videos |
| `YouTube Account ID` | Blotato account ID (blank = skip platform) |
| `Instagram Account ID` | Blotato account ID |
| `TikTok Account ID` | Blotato account ID |
| `Facebook Account ID` | Blotato account ID |
| `X Account ID` | Blotato account ID |
| `Linkedin Account ID` | Blotato account ID |
| `Pinterest Account ID` | Blotato account ID |
| `Pinterest Board ID` | Target Pinterest board |
| `Bluesky Account ID` | Blotato account ID |
| `Threads Account ID` | Blotato account ID |
| `Telegram Access Token` | Bot token for publish notifications (optional) |
| `Telegram Chat ID` | Chat to notify (optional) |

`examples/config.example.json` mirrors this schema and doubles as the dry-run fixture.

### Data tables (key fields the code reads/writes)

- **X** — `Handle` (one row per account to scrape)
- **Ideas** — `Name`, `Link`, `Date`, `Text`, `Views`, `Retweets`, `Video (sec)`, `Source Score`, `Status`
- **Create** — `Name`, `Status` (`Scripting` → `Get X Video` → `Voice` → `Avatar` → `Combine Videos` → `Caption` → `Review` → `Schedule` → `Published`), `YT Short Script`, `Source Text`, `Caption Drive`, `Voiceover 3sec`
- **Avatars** — `Avatar link`, `Avatar Animated` / `5s Vertical Vid` (attachment)
- **Music** — `Music Link`, `Music mp3` (attachment)

## Commands

```bash
python3 content_mate.py scrape              # Scrape X handles for new video-tweet Ideas
python3 content_mate.py create              # Create a video from the best unprocessed Idea
python3 content_mate.py create <idea_id>    # Create a video from a specific Idea record
python3 content_mate.py publish             # Publish all videos with Status="Schedule"
python3 content_mate.py auto                # Full pipeline: scrape → create 5 → publish
python3 content_mate.py auto --count 3      # Same, but create 3 videos
python3 content_mate.py status              # Show per-status counts across the pipeline
python3 content_mate.py <command> --dry-run # Print the plan, touch nothing
```

The typical workflow: run `scrape` (or a scheduled `auto`), review generated videos in Airtable, flip records from `Review` to `Schedule`, then run `publish`.

## Architecture

- `content_mate.py` — CLI entry point and `auto`/`status` orchestration
- `scraper.py` — X/Twitter scraping into the Ideas table
- `creator.py` — script, voiceover, lip-sync, ffmpeg assembly, captions
- `publisher.py` — captioning per platform + Blotato scheduling + Telegram notify
- `config.py` — env-var settings + Setup-table config loader
- `airtable_utils.py` — thin Airtable REST client
- `dry_run.py` — no-network execution plans for every command
- `examples/config.example.json` — Setup-table mirror used by `--dry-run`

## License

MIT — see [LICENSE](LICENSE).
