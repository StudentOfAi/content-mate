#!/usr/bin/env python3
"""
Content Mate v2.2 — Publisher Module
Replaces: n8n Publish Schedule → Blotato → 9 platforms

Finds records with Status="Schedule", generates platform-specific captions,
uploads via Blotato, and SCHEDULES posts across Manila publish slots
(7:00AM · 10:00AM · 12:30PM · 4:00PM · 9:00PM) using Blotato's scheduledTime.
One run queues the whole day — no spam blast.
"""

import json
import random
import subprocess
import time
from datetime import datetime, timezone, timedelta
from zoneinfo import ZoneInfo
from airtable_utils import AirtableClient, api_request, api_get

BLOTATO_API = "https://backend.blotato.com/v2"
MANILA_TZ = ZoneInfo("Asia/Manila")

# Publish slots in Manila time: (hour, minute)
PUBLISH_SLOTS = [(7, 0), (10, 0), (12, 30), (16, 0), (21, 0)]


def log(msg):
    ts = datetime.now().strftime("%H:%M:%S")
    print(f"[{ts}] {msg}")


def get_next_slots(count: int) -> list:
    """Return the next `count` available Manila publish slots as UTC datetimes.
    Skips any slot that is less than 5 minutes from now.
    Rolls into tomorrow (and beyond) if needed."""
    now_manila = datetime.now(MANILA_TZ)
    slots = []
    day_offset = 0
    while len(slots) < count:
        for hour, minute in PUBLISH_SLOTS:
            candidate = now_manila.replace(
                hour=hour, minute=minute, second=0, microsecond=0
            ) + timedelta(days=day_offset)
            if candidate > now_manila + timedelta(minutes=5):
                slots.append(candidate.astimezone(timezone.utc))
            if len(slots) == count:
                break
        day_offset += 1
    return slots


def slot_label(dt_utc: datetime) -> str:
    """Human-readable Manila time label for a UTC slot."""
    manila = dt_utc.astimezone(MANILA_TZ)
    return manila.strftime("%a %b %-d · %-I:%M%p").replace("AM", "am").replace("PM", "pm")


# ── Caption Generation ──────────────────────────────────────────────────────

CAPTION_SYSTEM_PROMPT = """You are a caption generator that returns ONLY a single valid JSON object with these keys:
"Instagram caption", "Facebook caption", "Twitter caption", "TikTok caption", "YouTube short caption", "YouTube short title", "LinkedIn caption", "Bluesky caption", "Threads caption", "Pinterest caption".

Goal
Create concise, platform-tailored captions for a short-form video. The user will provide a YouTube or short-form script as input. Extract the hook, the core benefit, and 1 to 2 concrete specifics. Focus entirely on delivering value, clarity, and insight. Do NOT include engagement prompts or calls to action. Never Include Hashtags.

Platform styles:
1. Instagram: 80-120 chars, hook + benefit, 1 emoji max
2. Facebook: 100-160 chars, friendly, value-focused
3. Twitter: 80-120 chars, tight hook + 1 detail
4. TikTok: 60-100 chars, high-energy hook
5. YouTube short caption: 100-150 chars, value statement
6. YouTube short title: 40-60 chars, outcome-led, strong verb
7. LinkedIn: 140-200 chars, professional, no emojis
8. Bluesky: 80-120 chars, conversational
9. Threads: 80-120 chars, casual
10. Pinterest: 100-150 chars, curiosity-driven

Return format:
{"Instagram caption": "...", "Facebook caption": "...", "Twitter caption": "...", "TikTok caption": "...", "YouTube short caption": "...", "YouTube short title": "...", "LinkedIn caption": "...", "Bluesky caption": "...", "Threads caption": "...", "Pinterest caption": "..."}"""


def generate_captions(config: dict, script: str, source_text: str) -> dict:
    """Generate platform-specific captions using GPT-4.1-mini."""
    url = "https://api.openai.com/v1/chat/completions"
    headers = {
        "Authorization": f"Bearer {config['openai_api_key']}",
        "Content-Type": "application/json"
    }
    body = {
        "model": "gpt-4.1-mini",
        "messages": [
            {"role": "system", "content": CAPTION_SYSTEM_PROMPT},
            {"role": "user", "content": (
                f"{script}\n\n{source_text}\n\n"
                "Make this into SEO optimized objects for each platform. "
                "For the Youtube Title, make sure to add the update name as the first word(s). "
                "NEVER use Hashtags"
            )}
        ],
        "response_format": {"type": "json_object"}
    }
    result = api_request(url, body, method="POST", headers=headers)
    content = result["choices"][0]["message"]["content"]
    return json.loads(content)


# ── Blotato Publishing ──────────────────────────────────────────────────────

def upload_media_to_blotato(config: dict, video_url: str) -> str:
    """Upload media to Blotato and return the public media URL."""
    result = subprocess.run(
        ["curl", "-s", "-X", "POST", f"{BLOTATO_API}/media",
         "-H", f"Authorization: Bearer {config['blotato_api_key']}",
         "-H", "Content-Type: application/json",
         "-d", json.dumps({"url": video_url})],
        capture_output=True, text=True
    )
    data = json.loads(result.stdout)
    media_url = data.get("url", "")
    log(f"  Blotato media: {media_url[:80]}...")
    return media_url


def blotato_post(config: dict, body: dict) -> dict:
    """Send a post request to Blotato."""
    result = subprocess.run(
        ["curl", "-s", "-X", "POST", f"{BLOTATO_API}/posts",
         "-H", f"Authorization: Bearer {config['blotato_api_key']}",
         "-H", "Content-Type: application/json",
         "-d", json.dumps(body)],
        capture_output=True, text=True
    )
    return json.loads(result.stdout) if result.stdout else {}


def schedule_to_all_platforms(config: dict, captions: dict, media_url: str,
                               scheduled_time: datetime) -> dict:
    """Schedule to all platforms via Blotato at the given UTC datetime.
    scheduledTime is a root-level sibling of 'post' — required by Blotato API."""
    yt_caption = captions.get("YouTube short caption", "")
    yt_title = captions.get("YouTube short title", "")
    fb_caption = captions.get("Facebook caption", "")
    scheduled_iso = scheduled_time.strftime("%Y-%m-%dT%H:%M:%S+00:00")

    results = {}

    # YouTube
    resp = blotato_post(config, {
        "post": {
            "accountId": config["youtube_account_id"],
            "content": {"text": f"{yt_caption} #short", "mediaUrls": [media_url], "platform": "youtube"},
            "target": {"targetType": "youtube", "title": yt_title,
                       "privacyStatus": "public", "shouldNotifySubscribers": False}
        },
        "scheduledTime": scheduled_iso
    })
    results["YouTube"] = resp.get("postSubmissionId", resp.get("message", "failed"))
    log(f"  {'V' if 'postSubmissionId' in resp else 'X'} YouTube: {results['YouTube'][:60]}")
    time.sleep(1)

    # TikTok
    resp = blotato_post(config, {
        "post": {
            "accountId": config["tiktok_account_id"],
            "content": {"text": yt_caption, "mediaUrls": [media_url], "platform": "tiktok"},
            "target": {"targetType": "tiktok", "privacyLevel": "PUBLIC_TO_EVERYONE",
                       "disabledComments": False, "disabledDuet": False, "disabledStitch": False,
                       "isBrandedContent": False, "isYourBrand": False, "isAiGenerated": True}
        },
        "scheduledTime": scheduled_iso
    })
    results["TikTok"] = resp.get("postSubmissionId", resp.get("message", "failed"))
    log(f"  {'V' if 'postSubmissionId' in resp else 'X'} TikTok: {results['TikTok'][:60]}")
    time.sleep(1)

    # Facebook
    resp = blotato_post(config, {
        "post": {
            "accountId": config["facebook_account_id"],
            "content": {"text": fb_caption, "mediaUrls": [media_url], "platform": "facebook"},
            "target": {"targetType": "facebook", "pageId": "1020436761157165"}
        },
        "scheduledTime": scheduled_iso
    })
    results["Facebook"] = resp.get("postSubmissionId", resp.get("message", "failed"))
    log(f"  {'V' if 'postSubmissionId' in resp else 'X'} Facebook: {results['Facebook'][:60]}")
    time.sleep(1)

    # Instagram
    resp = blotato_post(config, {
        "post": {
            "accountId": config["instagram_account_id"],
            "content": {"text": yt_caption, "mediaUrls": [media_url], "platform": "instagram"},
            "target": {"targetType": "instagram"}
        },
        "scheduledTime": scheduled_iso
    })
    results["Instagram"] = resp.get("postSubmissionId", resp.get("message", "failed"))
    log(f"  {'V' if 'postSubmissionId' in resp else 'X'} Instagram: {results['Instagram'][:60]}")
    time.sleep(1)

    # LinkedIn
    resp = blotato_post(config, {
        "post": {
            "accountId": config["linkedin_account_id"],
            "content": {"text": yt_caption, "mediaUrls": [media_url], "platform": "linkedin"},
            "target": {"targetType": "linkedin"}
        },
        "scheduledTime": scheduled_iso
    })
    results["LinkedIn"] = resp.get("postSubmissionId", resp.get("message", "failed"))
    log(f"  {'V' if 'postSubmissionId' in resp else 'X'} LinkedIn: {results['LinkedIn'][:60]}")
    time.sleep(1)

    # X/Twitter
    resp = blotato_post(config, {
        "post": {
            "accountId": config["x_account_id"],
            "content": {"text": f"{yt_caption} ", "mediaUrls": [media_url], "platform": "twitter"},
            "target": {"targetType": "twitter"}
        },
        "scheduledTime": scheduled_iso
    })
    results["X"] = resp.get("postSubmissionId", resp.get("message", "failed"))
    log(f"  {'V' if 'postSubmissionId' in resp else 'X'} X/Twitter: {results['X'][:60]}")
    time.sleep(1)

    # Pinterest — requires a board ID; skip if not configured
    if config.get("pinterest_board_id"):
        resp = blotato_post(config, {
            "post": {
                "accountId": config["pinterest_account_id"],
                "content": {"text": yt_caption, "mediaUrls": [media_url], "platform": "pinterest"},
                "target": {"targetType": "pinterest", "boardId": config["pinterest_board_id"]}
            },
            "scheduledTime": scheduled_iso
        })
        results["Pinterest"] = resp.get("postSubmissionId", resp.get("message", "failed"))
        log(f"  {'V' if 'postSubmissionId' in resp else 'X'} Pinterest: {results['Pinterest'][:60]}")
        time.sleep(1)
    else:
        results["Pinterest"] = "skipped (no board ID configured)"
        log("  - Pinterest: skipped (add Pinterest Board ID to Airtable Setup)")

    # Bluesky
    if config.get("bluesky_account_id"):
        resp = blotato_post(config, {
            "post": {
                "accountId": config["bluesky_account_id"],
                "content": {"text": yt_caption, "mediaUrls": [media_url], "platform": "bluesky"},
                "target": {"targetType": "bluesky"}
            },
            "scheduledTime": scheduled_iso
        })
        results["Bluesky"] = resp.get("postSubmissionId", resp.get("message", "failed"))
        log(f"  {'V' if 'postSubmissionId' in resp else 'X'} Bluesky: {results['Bluesky'][:60]}")
        time.sleep(1)
    else:
        results["Bluesky"] = "skipped (not connected)"
        log("  - Bluesky: skipped (account not connected)")

    # Threads
    if config.get("threads_account_id"):
        resp = blotato_post(config, {
            "post": {
                "accountId": config["threads_account_id"],
                "content": {"text": yt_caption, "mediaUrls": [media_url], "platform": "threads"},
                "target": {"targetType": "threads"}
            },
            "scheduledTime": scheduled_iso
        })
        results["Threads"] = resp.get("postSubmissionId", resp.get("message", "failed"))
        log(f"  {'V' if 'postSubmissionId' in resp else 'X'} Threads: {results['Threads'][:60]}")
    else:
        results["Threads"] = "skipped (not connected)"
        log("  - Threads: skipped (account not connected)")

    return results


# ── Telegram Notification ──────────────────────────────────────────────────

def send_telegram(config: dict, message: str):
    """Send Telegram notification."""
    token = config.get("telegram_token", "")
    chat_id = config.get("telegram_chat_id", "")
    if not token or not chat_id:
        return
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    try:
        api_request(url, {"chat_id": chat_id, "text": message, "parse_mode": "HTML"}, method="POST")
    except Exception as e:
        log(f"  Telegram failed: {e}")


# ── Main Publisher Pipeline ─────────────────────────────────────────────────

def run_publisher(config: dict):
    """Find Schedule records, assign Manila time slots, queue via Blotato.
    Up to 5 videos per run — one per Manila slot (7AM·10AM·12:30PM·4PM·9PM)."""
    at = AirtableClient(config)

    log("=== Publisher: Starting ===")

    records = at.search(
        config["table_create"],
        formula='IF(FIND("Schedule", {Status}), 1, 0)',
        sort_field="Date Created",
        sort_dir="asc",
        max_records=5
    )

    if not records:
        log("No records with Status='Schedule' found")
        return 0

    slots = get_next_slots(len(records))
    log(f"Found {len(records)} video(s) → scheduling across {len(slots)} Manila slot(s):")
    for i, (rec, slot) in enumerate(zip(records, slots)):
        name = rec.get("fields", {}).get("Name", "?")
        log(f"  {i+1}. {slot_label(slot)} Manila  —  {name}")

    queued = 0
    for rec, slot_utc in zip(records, slots):
        fields = rec.get("fields", {})
        record_id = rec["id"]
        name = fields.get("Name", "?")
        script = fields.get("YT Short Script", "")
        source_text = fields.get("Source Text", "")
        video_url = fields.get("Caption Drive", "")

        if not video_url:
            log(f"\n  Skipping {name}: no video URL (set Caption Drive in Airtable)")
            continue

        log(f"\nQueuing: {name}  →  {slot_label(slot_utc)} Manila")

        log("  Generating captions...")
        captions = generate_captions(config, script, source_text)
        yt_title = captions.get("YouTube short title", name)

        log("  Uploading to Blotato...")
        media_url = upload_media_to_blotato(config, video_url)

        log("  Scheduling on all platforms...")
        results = schedule_to_all_platforms(config, captions, media_url, slot_utc)

        at.update_record(config["table_create"], record_id, {
            "Status": "Published",
            "Publish Time": slot_utc.isoformat(),
        })

        schedule_count = len(at.search(config["table_create"], formula='{Status} = "Schedule"'))
        review_count = len(at.search(config["table_create"], formula='{Status} = "Review"'))
        published_count = len(at.search(config["table_create"], formula='{Status} = "Published"'))

        emojis = ['🔥', '✨', '🚀', '🎬', '💫', '🤯', '🎉', '🥳', '💡', '⚡️']
        msg = (
            f"{random.choice(emojis)} Scheduled: {slot_label(slot_utc)} Manila\n"
            f"{yt_title}\n\n"
            f"Schedule / Review / Published: {schedule_count} / {review_count} / {published_count}"
        )
        send_telegram(config, msg)

        queued += 1
        log(f"  Done: {name}")

    log(f"\n=== Publisher: Done. Queued {queued} video(s) in Blotato ===")
    return queued


if __name__ == "__main__":
    from config import get_airtable_token, load_config
    token = get_airtable_token()
    cfg = load_config(token)
    run_publisher(cfg)
