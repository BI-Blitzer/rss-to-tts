import sqlite3
import feedparser
import requests
from bs4 import BeautifulSoup
import sys
from datetime import datetime, timezone, timedelta
import argparse
import logging
import logging.handlers
import os
from gradio_client import Client
from dotenv import load_dotenv

load_dotenv()

# ------------------------------
# Logging Setup
# ------------------------------
handler = logging.handlers.RotatingFileHandler(
    'rss_update.log',
    maxBytes=5*1024*1024,       # 5 MB per file
    backupCount=5               # Keep 5 old files
)
handler.setFormatter(logging.Formatter('%(asctime)s | %(levelname)-8s | %(message)s'))
logging.getLogger().addHandler(handler)
logging.getLogger().setLevel(logging.INFO)
logging.getLogger().addHandler(logging.StreamHandler())

logging.info("=== RSS-to-DB + TTS script started ===")
logging.info(f"Working directory: {os.getcwd()}")

# ------------------------------
# Configuration
# ------------------------------
DB_PATH      = os.getenv("DB_PATH", "articles.db")
AUDIO_FOLDER = os.getenv("AUDIO_FOLDER", "audio")
os.makedirs(AUDIO_FOLDER, exist_ok=True)

TTS_URL      = os.getenv("TTS_URL", "http://127.0.0.1:7860/")
TTS_ENGINE   = os.getenv("TTS_ENGINE", "Kokoro TTS")
KOKORO_VOICE = os.getenv("KOKORO_VOICE", "af_heart")
KOKORO_SPEED = float(os.getenv("KOKORO_SPEED", "1"))

RETENTION_DAYS = int(os.getenv("RETENTION_DAYS", "7"))
DELETE_AUDIO   = os.getenv("DELETE_AUDIO", "true").lower() == "true"
DELETE_TEXT    = os.getenv("DELETE_TEXT", "false").lower() == "true"

parser = argparse.ArgumentParser(description="Fetch RSS feeds, extract clean text, generate TTS audio")
parser.add_argument("--feed", type=str, help="Specific RSS feed URL to process (optional)")
args = parser.parse_args()

SINGLE_FEED = args.feed.strip() if args.feed else None

# ------------------------------
# TTS Client (Pinokio / Ultimate TTS Studio Pro)
# ------------------------------
try:
    TTS_CLIENT = Client(TTS_URL)
    logging.info("TTS client connected successfully.")
except Exception as e:
    TTS_CLIENT = None
    logging.warning(f"TTS client connection failed: {e}. Audio generation will be skipped.")

# ------------------------------
# Clean RSS description to readable text
# ------------------------------
def clean_description_to_text(html_content):
    if not html_content:
        return ""
    soup = BeautifulSoup(html_content, 'html.parser')

    for elem in soup(["script", "style", "figure", "figcaption", "img", "picture", "a", "iframe", "noscript"]):
        elem.extract()

    junk_classes = ["field--name-field-recommendations", "loading-recommendations", "related-posts", "schema.org"]
    for cls in junk_classes:
        for elem in soup.find_all(class_=lambda c: c and cls in c):
            elem.extract()

    for text_node in soup.find_all(text=lambda t: t and "Loading recommendations" in t.strip()):
        text_node.extract()

    paragraphs = []
    for tag in soup.find_all(['p', 'h1', 'h2', 'h3', 'h4', 'blockquote', 'li']):
        cleaned = tag.get_text(strip=True)
        if cleaned:
            paragraphs.append(cleaned)

    full_text = '\n\n'.join(paragraphs)

    lines = [line for line in full_text.split('\n\n')
             if not any(junk in line.lower() for junk in ['loading recommendations', 'related', 'subscribe', 'comments', 'advertisement'])]

    return '\n\n'.join(lines).strip()[:12000]

# ------------------------------
# Fallback: Extract from webpage (if RSS description missing/short)
# ------------------------------
def extract_article_text_from_web(url):
    try:
        headers = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36'}
        response = requests.get(url, headers=headers, timeout=15)
        response.raise_for_status()
        soup = BeautifulSoup(response.text, 'html.parser')

        main_div = soup.find('div', class_=lambda c: c and 'NodeContent_mainContent' in c)
        if not main_div:
            main_div = soup.find(attrs={"property": "schema:text"}) or soup.find('article')

        if not main_div:
            return None

        for elem in main_div(["script", "style", "figure", "figcaption", "nav", "aside", "footer", "header", "form", "iframe"]):
            elem.extract()

        for t in main_div.find_all(text=lambda txt: txt and "Loading recommendations" in txt):
            t.extract()

        text = main_div.get_text(separator='\n\n', strip=True)
        text = '\n\n'.join(line.strip() for line in text.split('\n') if line.strip())
        return text[:12000]
    except Exception as e:
        logging.error(f"Web extraction failed for {url}: {e}")
        return None

# ------------------------------
# Generate TTS audio using Kokoro (via unified endpoint)
# ------------------------------
def generate_tts_audio(text, article_id):
    if not TTS_CLIENT:
        logging.warning("TTS client unavailable. Skipping audio.")
        return None

    try:
        slug = ''.join(c if c.isalnum() else '_' for c in text[:50]).rstrip('_')
        wav_path = os.path.join(AUDIO_FOLDER, f"{article_id}_{slug}.wav")

        result = TTS_CLIENT.predict(
            text_input=text,
            tts_engine=TTS_ENGINE,
            audio_format="wav",
            kokoro_voice=KOKORO_VOICE,
            kokoro_speed=KOKORO_SPEED,

            # Higgs required params
            higgs_ref_audio=None,
            higgs_ref_text="",
            higgs_voice_preset="EMPTY",
            higgs_system_prompt="",
            higgs_temperature=1,
            higgs_top_p=0.95,
            higgs_top_k=50,
            higgs_max_tokens=1024,
            higgs_ras_win_len=7,
            higgs_ras_win_max_num_repeat=2,

            # IndexTTS2 required params
            indextts2_ref_audio=None,
            indextts2_emotion_mode="audio_reference",
            indextts2_emotion_audio=None,
            indextts2_emotion_description="",
            indextts2_emo_alpha=1,
            indextts2_happy=0,
            indextts2_angry=0,
            indextts2_sad=0,
            indextts2_afraid=0,
            indextts2_disgusted=0,
            indextts2_melancholic=0,
            indextts2_surprised=0,
            indextts2_calm=1,
            indextts2_temperature=0.8,
            indextts2_top_p=0.9,
            indextts2_top_k=50,
            indextts2_repetition_penalty=1.1,
            indextts2_max_mel_tokens=1500,
            indextts2_seed=0,
            indextts2_use_random=False,

            # Other engines minimal defaults
            chatterbox_ref_audio=None,
            chatterbox_exaggeration=0.5,
            chatterbox_temperature=0.8,
            chatterbox_cfg_weight=0.5,
            chatterbox_chunk_size=300,
            chatterbox_seed=0,
            fish_ref_audio=None,
            fish_ref_text="",
            fish_temperature=0.8,
            fish_top_p=0.8,
            fish_repetition_penalty=1.1,
            fish_max_tokens=1024,
            fish_seed=0,

            # Post-processing
            gain_db=0,
            enable_eq=False,
            enable_reverb=False,
            enable_echo=False,
            enable_pitch=False,

            api_name="/generate_unified_tts"
        )

        if isinstance(result, str) and os.path.isfile(result):
            os.rename(result, wav_path)
        elif isinstance(result, tuple) and len(result) > 0 and isinstance(result[0], str):
            os.rename(result[0], wav_path)
        else:
            logging.warning(f"Unexpected TTS result: {type(result)}")
            return None

        logging.info(f"Generated audio: {wav_path}")
        return wav_path
    except Exception as e:
        logging.error(f"TTS failed for article {article_id}: {str(e)}")
        return None

def cleanup_old_records():
    if RETENTION_DAYS <= 0:
        logging.info("Retention disabled (keep forever). Skipping cleanup.")
        return

    cutoff_date = (datetime.now(timezone.utc) - timedelta(days=RETENTION_DAYS)).isoformat()
    logging.info(f"Cleaning up records older than {cutoff_date} (retention: {RETENTION_DAYS} days)")

    deleted_rows = 0
    deleted_audio_files = 0

    try:
        cursor.execute("""
            SELECT id, added_at, audio_file
            FROM articles
            WHERE added_at < ?
            ORDER BY added_at ASC
        """, (cutoff_date,))

        for row in cursor.fetchall():
            aid, added_at, audio_path = row
            logging.info(f"Deleting old article ID {aid} (added {added_at})")

            if DELETE_AUDIO and audio_path:
                full_path = os.path.join(os.getcwd(), audio_path)
                if os.path.isfile(full_path):
                    try:
                        os.remove(full_path)
                        deleted_audio_files += 1
                        logging.info(f"  Removed audio: {audio_path}")
                    except Exception as e:
                        logging.warning(f"  Failed to delete audio {audio_path}: {e}")

            if DELETE_TEXT:
                cursor.execute("DELETE FROM articles WHERE id = ?", (aid,))
            else:
                cursor.execute("""
                    UPDATE articles
                    SET extracted_text = NULL,
                        audio_file = NULL
                    WHERE id = ?
                """, (aid,))

            deleted_rows += 1

        logging.info(f"Cleanup complete: deleted/updated {deleted_rows} rows, removed {deleted_audio_files} audio files")

    except Exception as e:
        logging.error(f"Cleanup failed: {e}")

# ------------------------------
# Database Setup
# ------------------------------
conn = sqlite3.connect(DB_PATH)
cursor = conn.cursor()

cursor.execute('''
    CREATE TABLE IF NOT EXISTS rss_feeds (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        feed_url TEXT UNIQUE NOT NULL,
        title TEXT,
        last_fetched TEXT,
        added_at TEXT DEFAULT CURRENT_TIMESTAMP
    )
''')

cursor.execute('''
    CREATE TABLE IF NOT EXISTS articles (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        feed_id INTEGER,
        title TEXT NOT NULL,
        link TEXT UNIQUE NOT NULL,
        pub_date TEXT,
        extracted_text TEXT,
        audio_file TEXT,
        added_at TEXT DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (feed_id) REFERENCES rss_feeds(id)
    )
''')

cursor.execute("PRAGMA table_info(articles)")
columns = [row[1] for row in cursor.fetchall()]
if 'played_at' not in columns:
    cursor.execute("ALTER TABLE articles ADD COLUMN played_at TEXT")
    conn.commit()

conn.commit()

# ------------------------------
# Determine feeds to process
# ------------------------------
feeds_to_process = []

if SINGLE_FEED:
    cursor.execute("SELECT id, title FROM rss_feeds WHERE feed_url = ?", (SINGLE_FEED,))
    row = cursor.fetchone()
    if row:
        feed_id, feed_title = row
    else:
        logging.info(f"Adding new feed: {SINGLE_FEED}")
        cursor.execute("INSERT INTO rss_feeds (feed_url) VALUES (?)", (SINGLE_FEED,))
        feed_id = cursor.lastrowid
        feed_title = None
    feeds_to_process.append((feed_id, SINGLE_FEED, feed_title))
else:
    cursor.execute("SELECT id, feed_url, title FROM rss_feeds")
    feeds_to_process = [(r[0], r[1], r[2]) for r in cursor.fetchall()]

    if not feeds_to_process:
        logging.error("No feeds in DB and no --feed provided. Exiting.")
        conn.close()
        sys.exit(0)

# ------------------------------
# Main processing loop
# ------------------------------
for feed_id, feed_url, known_title in feeds_to_process:
    logging.info(f"\nProcessing feed: {feed_url}")

    try:
        feed = feedparser.parse(feed_url)
        if feed.bozo:
            logging.warning(f"Feed parsing warning: {feed.bozo_exception}")

        feed_title = feed.feed.get('title', known_title or "Untitled Feed")
        if not known_title:
            cursor.execute("UPDATE rss_feeds SET title = ? WHERE id = ?", (feed_title, feed_id))

        now_str = datetime.now(timezone.utc).isoformat()
        cursor.execute("UPDATE rss_feeds SET last_fetched = ? WHERE id = ?", (now_str, feed_id))

        added_count = 0
        for entry in feed.entries:
            title = entry.get('title', 'No Title')
            link = entry.get('link')
            if not link:
                continue

            pub_date = entry.get('published') or entry.get('updated') or datetime.now(timezone.utc).isoformat()

            cursor.execute("SELECT 1 FROM articles WHERE link = ?", (link,))
            if cursor.fetchone():
                logging.info(f"  Skipped (exists): {title[:60]}...")
                continue

            description_html = entry.get('description', '').strip()
            if description_html and len(description_html) > 500:
                text = clean_description_to_text(description_html)
            else:
                text = extract_article_text_from_web(link)

            if not text or len(text.strip()) < 200:
                logging.warning(f"  Skipping (no usable text): {title}")
                continue

            cursor.execute('''
                INSERT INTO articles
                (feed_id, title, link, pub_date, extracted_text)
                VALUES (?, ?, ?, ?, ?)
            ''', (feed_id, title, link, pub_date, text))

            article_id = cursor.lastrowid

            audio_path = generate_tts_audio(text, article_id)
            if audio_path:
                cursor.execute("UPDATE articles SET audio_file = ? WHERE id = ?", (audio_path, article_id))

            added_count += 1
            logging.info(f"  Added: {title[:70]}... (ID: {article_id})")

        logging.info(f"  New articles added: {added_count}")

    except Exception as e:
        logging.error(f"  Error processing feed {feed_url}: {e}")

# ── Backlog: generate missing audio ───────────────────────────────
logging.info("Starting backlog TTS generation for missing audio...")
cursor.execute("""
    SELECT id, extracted_text
    FROM articles
    WHERE audio_file IS NULL
      AND extracted_text IS NOT NULL
      AND length(extracted_text) > 200
    ORDER BY added_at ASC
    LIMIT 10
""")

backlog_count = 0
for row in cursor.fetchall():
    aid, txt = row
    path = generate_tts_audio(txt, aid)
    if path:
        cursor.execute("UPDATE articles SET audio_file = ? WHERE id = ?", (path, aid))
        backlog_count += 1
    else:
        logging.warning(f"Backlog TTS failed for article {aid}")

logging.info(f"Backlog complete: generated {backlog_count} new audio files")

cleanup_old_records()

conn.commit()
conn.close()

logging.info("Database update complete.")
