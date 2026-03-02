import sqlite3
import os
import subprocess
from datetime import datetime, timezone
from dotenv import load_dotenv

load_dotenv()

# ────────────────────────────────────────────────────────────────
# Configuration
# ────────────────────────────────────────────────────────────────
DB_PATH        = os.getenv("DB_PATH", "articles.db")
M3U_PATH       = os.getenv("M3U_PATH", "radio_playlist.m3u")
AUDIO_FOLDER   = os.getenv("AUDIO_FOLDER", "audio")
VLC_PATH       = os.getenv("VLC_PATH", r"C:\Program Files\VideoLAN\VLC\vlc.exe")
PLAYBACK_SPEED = float(os.getenv("PLAYBACK_SPEED", "2.5"))

# ────────────────────────────────────────────────────────────────
# Build playlist: today's unplayed articles
# ────────────────────────────────────────────────────────────────
def build_daily_unplayed_playlist():
    today_start = datetime.now(timezone.utc).replace(
        hour=0, minute=0, second=0, microsecond=0
    ).isoformat()

    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    cursor.execute("""
        SELECT id, title, audio_file
        FROM articles
        WHERE audio_file IS NOT NULL
          AND pub_date >= ?
          AND played_at IS NULL
        ORDER BY pub_date ASC
    """, (today_start,))

    entries = []
    played_ids = []

    for aid, title, rel_path in cursor.fetchall():
        full_path = os.path.abspath(os.path.join(AUDIO_FOLDER, os.path.basename(rel_path)))
        if os.path.isfile(full_path):
            entries.append(f"#EXTINF:-1,{title}")
            entries.append(full_path)
            played_ids.append(aid)
        else:
            print(f"Warning: Missing audio: {full_path}")

    conn.close()

    if not entries:
        print("No unplayed audio files for today.")
        return False, []

    with open(M3U_PATH, "w", encoding="utf-8") as f:
        f.write("#EXTM3U\n")
        f.write("\n".join(entries) + "\n")

    print(f"Playlist created: {M3U_PATH} ({len(entries)//2} tracks)")
    return True, played_ids

# ────────────────────────────────────────────────────────────────
# Launch VLC at configured speed (no loop)
# ────────────────────────────────────────────────────────────────
def play_with_vlc():
    if not os.path.isfile(VLC_PATH):
        print(f"VLC not found: {VLC_PATH}")
        return False

    try:
        proc = subprocess.Popen([
            VLC_PATH,
            M3U_PATH,
            f"--rate={PLAYBACK_SPEED}",
            "--no-loop",
            "--no-random",
            "--no-video"
        ])
        print(f"VLC launched at {PLAYBACK_SPEED}x speed. Playing today's unplayed articles.")
        print("→ Listen through or close VLC when done.")
        return proc
    except Exception as e:
        print(f"Failed to launch VLC: {e}")
        return None

# ────────────────────────────────────────────────────────────────
# Mark articles as played after VLC finishes
# ────────────────────────────────────────────────────────────────
def mark_as_played(article_ids):
    if not article_ids:
        return

    now_str = datetime.now(timezone.utc).isoformat()
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    updated = 0
    for aid in article_ids:
        cursor.execute("UPDATE articles SET played_at = ? WHERE id = ?", (now_str, aid))
        updated += cursor.rowcount

    conn.commit()
    conn.close()
    print(f"Marked {updated} articles as complete (played_at set).")

# ────────────────────────────────────────────────────────────────
# Main
# ────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    print("Radio Jockey - Building today's unplayed playlist...")
    success, played_ids = build_daily_unplayed_playlist()

    if success:
        proc = play_with_vlc()
        if proc:
            proc.wait()
            print("VLC playback finished or was closed.")
            mark_as_played(played_ids)
        else:
            print("Playback launch failed — nothing marked as complete.")
    else:
        print("Nothing new to play today.")
