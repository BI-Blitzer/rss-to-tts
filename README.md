# RSS to TTS — Personal Radio Pipeline

Turns RSS feeds into a spoken audio playlist. New articles are fetched on a schedule, converted to speech via a local Kokoro TTS engine, and played back through VLC at your preferred speed.

## How It Works

```
RSS Feeds
    │
    ▼
main.py  ──► extracts article text ──► Kokoro TTS (Pinokio) ──► audio/*.wav
    │                                                                  │
    └──► articles.db ◄─────────────────────────────────────────────────┘
              │
              ▼
        radio_jockey.py  ──► radio_playlist.m3u ──► VLC
```

**`main.py`** — Run on a schedule (e.g. every 30 minutes via Task Scheduler). Fetches all registered RSS feeds, extracts clean article text, generates WAV audio via a local Kokoro TTS Gradio server, and stores everything in a SQLite database. Also runs a backlog pass and cleans up articles older than the configured retention window.

**`radio_jockey.py`** — Run manually when you want to listen. Builds an M3U playlist of today's unplayed articles and launches VLC. When VLC closes, articles are marked as played.

## Prerequisites

- **Python 3.9+**
- **[Pinokio](https://pinokio.computer/)** with the *Ultimate TTS Studio Pro* app installed and running (provides the Kokoro TTS Gradio server on `http://127.0.0.1:7860/` by default)
- **[VLC media player](https://www.videolan.org/vlc/)** installed

## Installation

```bash
git clone https://github.com/YOUR_USERNAME/rss-to-tts.git
cd rss-to-tts
pip install -r requirements.txt
cp .env.example .env
```

Edit `.env` to match your machine — at minimum set `VLC_PATH` if VLC is not in the default location.

## Configuration

All settings live in `.env`. Copy `.env.example` to get started.

| Variable | Default | Description |
|---|---|---|
| `TTS_URL` | `http://127.0.0.1:7860/` | URL of the running Pinokio TTS Gradio server |
| `TTS_ENGINE` | `Kokoro TTS` | Engine name passed to the unified TTS endpoint |
| `KOKORO_VOICE` | `af_heart` | Kokoro voice ID |
| `KOKORO_SPEED` | `1` | TTS generation speed multiplier |
| `VLC_PATH` | `C:\Program Files\VideoLAN\VLC\vlc.exe` | Full path to `vlc.exe` |
| `PLAYBACK_SPEED` | `2.5` | VLC playback rate (e.g. `2.5` = 2.5× speed) |
| `RETENTION_DAYS` | `7` | Days to keep articles before cleanup (`0` = keep forever) |
| `DELETE_AUDIO` | `true` | Delete WAV files when articles expire |
| `DELETE_TEXT` | `false` | Also null out extracted text on cleanup |
| `DB_PATH` | `articles.db` | SQLite database path |
| `AUDIO_FOLDER` | `audio` | Directory for generated WAV files |

## Usage

### Adding feeds

The first time you run `main.py` with a `--feed` URL it is registered in the database. Subsequent runs without `--feed` process all registered feeds automatically.

```bash
# Register and process a new feed
python main.py --feed "https://feeds.example.com/rss"

# Process all registered feeds
python main.py
```

### Listening

```bash
python radio_jockey.py
```

Plays all of today's unplayed articles through VLC at the configured speed. When you close VLC (or playback finishes), those articles are marked as played and won't appear again.

### Scheduling (Windows Task Scheduler)

Create a basic task that runs `python main.py` from the project directory on your preferred interval (every 30–60 minutes works well). Make sure the task uses the correct Python executable and sets the working directory to the project folder.

## Project Structure

```
rss_to_tts/
├── main.py              # Feed fetcher + TTS generator
├── radio_jockey.py      # Playlist builder + VLC launcher
├── .env.example         # Config template
├── requirements.txt
└── articles.db          # SQLite DB (gitignored, created on first run)
```

The `audio/` directory, `articles.db`, `radio_playlist.m3u`, and all log files are excluded from git.

## Text Extraction

Article text comes from two sources, tried in order:

1. **RSS description** — if the feed provides >500 characters of content, it is cleaned and used directly (HTML stripped, boilerplate removed)
2. **Web scrape fallback** — if the RSS description is short or absent, the article URL is fetched and the main content container is extracted

Articles yielding fewer than 200 characters of usable text are skipped.
