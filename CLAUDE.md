# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What This Project Does

A two-script Python pipeline that:
1. **`main.py`** — Fetches RSS feeds, extracts article text (from RSS description or by scraping the article URL), generates WAV audio via a local Kokoro TTS server (Pinokio / Ultimate TTS Studio Pro), and stores everything in a SQLite database. Runs on a schedule via Windows Task Scheduler.
2. **`radio_jockey.py`** — Reads today's unplayed articles from the DB, builds an M3U playlist, launches VLC at configurable speed, and marks articles as `played_at` after VLC exits.

## Prerequisites

- **Pinokio** with the *Ultimate TTS Studio Pro* app running (provides the Kokoro TTS Gradio server)
- **VLC** installed (default: `C:\Program Files\VideoLAN\VLC\vlc.exe`)
- Python dependencies: `pip install feedparser requests beautifulsoup4 gradio_client python-dotenv`

## Setup

1. Copy `.env.example` to `.env` and adjust paths/settings for your machine
2. Add RSS feed URLs to the database via `--feed` on first run

## Running the Scripts

```bash
# Process all feeds in the DB
python main.py

# Add a new feed (or process a single existing one)
python main.py --feed "https://example.com/feed.rss"

# Play today's unplayed audio through VLC
python radio_jockey.py
```

## Configuration (`.env`)

| Variable | Default | Purpose |
|---|---|---|
| `TTS_URL` | `http://127.0.0.1:7860/` | Pinokio Gradio TTS server URL |
| `TTS_ENGINE` | `Kokoro TTS` | Engine name passed to unified endpoint |
| `KOKORO_VOICE` | `af_heart` | Kokoro voice ID |
| `KOKORO_SPEED` | `1` | TTS speech speed multiplier |
| `VLC_PATH` | `C:\Program Files\...` | Full path to `vlc.exe` |
| `PLAYBACK_SPEED` | `2.5` | VLC playback rate |
| `RETENTION_DAYS` | `7` | Days before cleanup (0 = keep forever) |
| `DELETE_AUDIO` | `true` | Remove WAV files on cleanup |
| `DELETE_TEXT` | `false` | Null out `extracted_text` on cleanup |
| `DB_PATH` | `articles.db` | SQLite database path |
| `AUDIO_FOLDER` | `audio` | Directory for generated WAV files |

## Database Schema

**`rss_feeds`**: `id, feed_url (UNIQUE), title, last_fetched, added_at`

**`articles`**: `id, feed_id, title, link (UNIQUE), pub_date, extracted_text, audio_file, added_at, played_at`

- `audio_file` stores a relative path like `audio/<id>_<slug>.wav`
- `played_at` is NULL until `radio_jockey.py` marks it after playback
- `extracted_text` is kept even after audio is deleted (controlled by `DELETE_TEXT`)

## TTS Integration

The TTS call uses the `/generate_unified_tts` Gradio API endpoint. The many parameters in `generate_tts_audio()` are required stubs for other engines (Higgs, IndexTTS2, Chatterbox, Fish) that the unified endpoint demands even when unused. Only the `kokoro_*` params are actively used.

## Text Extraction Strategy

1. If RSS `description` field is >500 chars → clean it with `clean_description_to_text()` (strips HTML, removes ZeroHedge-specific junk classes)
2. Otherwise → scrape the article URL via `extract_article_text_from_web()` (targets `NodeContent_mainContent` div, falls back to `schema:text` property or `<article>` tag)
3. Articles with <200 chars of usable text are skipped
4. Text is capped at 12,000 chars before TTS generation

## Files Not in Git

`articles.db`, `audio/`, `*.log`, `radio_playlist.m3u`, and `.env` are all excluded via `.gitignore`.
