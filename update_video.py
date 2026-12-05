"""Downloads yesterday's observatory footage from ONC and stitches it into one looping video.

launch.py runs this in the background every time the display is started. It can also
be run on its own, e.g. from Task Scheduler:

    .venv\\Scripts\\python.exe update_video.py           (skips if yesterday's video is already on screen)
    .venv\\Scripts\\python.exe update_video.py --force   (downloads again anyway)
    .venv\\Scripts\\python.exe update_video.py --test    (quick test: only 2 clips)

The ONC API token is read from the .env file (see .env.example). TEST_MODE=yes in .env
turns on test mode for every update, including ones started by the desktop shortcut.
"""
import argparse
import concurrent.futures
import glob
import os
import re
import shutil
import subprocess
import sys
from datetime import datetime, timedelta, timezone

import config
from config import log_message

MIN_CLIPS = 12            # fewer clips than this and we keep showing the current video
TEST_CLIPS = 2            # test mode downloads only this many clips
TEST_TAG = "_TEST"        # added to test-mode file names
CLIP_SECONDS = 300       # each ONC archive clip is 5 minutes long
DOWNLOAD_WORKERS = 12
LOCK_FILE = os.path.join(config.WORK_DIR, "update.lock")
CREATE_NO_WINDOW = 0x08000000
CLIP_TIME_RE = re.compile(r"(\d{8}T\d{6})")


# --- Run only one update at a time ----------------------------------------------
def acquire_lock():
    """Creates the lock file. Returns False if another update is still running."""
    os.makedirs(config.WORK_DIR, exist_ok=True)
    for _ in range(2):
        try:
            fd = os.open(LOCK_FILE, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            try:
                with open(LOCK_FILE) as f:
                    owner = int(f.read().strip() or 0)
            except (OSError, ValueError):
                owner = 0
            if config.pid_alive(owner):
                return False
            # Left behind by an update that was stopped part-way: take it over.
            try:
                os.remove(LOCK_FILE)
            except OSError:
                return False
            continue
        os.write(fd, str(os.getpid()).encode())
        os.close(fd)
        return True
    return False


def release_lock():
    try:
        os.remove(LOCK_FILE)
    except OSError:
        pass


# --- Helpers ----------------------------------------------------------------------
def yesterday_window():
    """Start/end of the previous local day, as ONC-format UTC strings, plus a YYYYMMDD label."""
    now_local = datetime.now(config.LOCAL_TZ)
    start = (now_local - timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
    end = start + timedelta(days=1) - timedelta(seconds=1)
    fmt = "%Y-%m-%dT%H:%M:%S.000Z"
    return (
        start.astimezone(timezone.utc).strftime(fmt),
        end.astimezone(timezone.utc).strftime(fmt),
        start.strftime("%Y%m%d"),
    )


def read_playlist():
    """Returns (video_name, vtt_name) from the playlist, or (None, None)."""
    try:
        with open(config.PLAYLIST_FILE, encoding="utf-8") as f:
            parts = f.read().strip().split(",")
        if len(parts) == 2:
            return parts[0], parts[1]
    except OSError:
        pass
    return None, None


def already_current(date_label):
    """True if yesterday's full video is already on display (a test-mode video doesn't count)."""
    video, _ = read_playlist()
    return bool(video) and video.startswith(f"video_{date_label}_") and TEST_TAG not in video \
        and os.path.exists(os.path.join(config.MEDIA_DIR, video))


def clip_start_time(path):
    """UTC start time from an ONC clip name such as CAMERA_20261120T000000.000Z.mp4."""
    match = CLIP_TIME_RE.search(os.path.basename(path))
    if not match:
        return None
    return datetime.strptime(match.group(1), "%Y%m%dT%H%M%S").replace(tzinfo=timezone.utc)


def format_vtt_time(seconds):
    hours, remainder = divmod(int(seconds), 3600)
    minutes, secs = divmod(remainder, 60)
    return f"{hours:02}:{minutes:02}:{secs:02}.000"


def write_text_atomic(path, text):
    """Writes a file so the web page never sees it half-written."""
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(text)
    os.replace(tmp, path)


def remove_old_media(keep):
    """Deletes old stitched videos/subtitles, keeping the names in `keep`."""
    for pattern in ("video_*.mp4", "timestamps_*.vtt"):
        for path in glob.glob(os.path.join(config.MEDIA_DIR, pattern)):
            if os.path.basename(path) not in keep:
                try:
                    os.remove(path)
                except OSError:
                    pass  # still being played; it will be removed next time


# --- The update -----------------------------------------------------------------------
def run_update(force, test):
    token = config.get_token()
    if not token:
        log_message("ERROR: No ONC API token set. Open the .env file in the BMSCDisplay folder "
                    "and paste your token after ONC_TOKEN=")
        return 1

    date_from, date_to, date_label = yesterday_window()
    if not force and not test and already_current(date_label):
        log_message(f"Video for {date_label} is already on display. Nothing to download.")
        return 0

    log_message("--------------------------------------------------")
    log_message("STARTING DAILY VIDEO UPDATE PROCESS")
    if test:
        log_message(f"TEST MODE: only {TEST_CLIPS} clips will be downloaded "
                    "(turn off by removing TEST_MODE from .env).")

    # A fresh, empty download folder each run, so leftovers from a failed run
    # (or anything else) never end up stitched into the video.
    shutil.rmtree(config.DOWNLOAD_DIR, ignore_errors=True)
    os.makedirs(config.DOWNLOAD_DIR, exist_ok=True)
    os.makedirs(config.MEDIA_DIR, exist_ok=True)

    log_message("Step 1: Connecting to ONC API...")
    try:
        from onc import ONC
        onc = ONC(token, outPath=config.DOWNLOAD_DIR)
    except Exception as e:
        log_message(f"ERROR: Could not connect to ONC API. Details: {e}. "
                    f"Please email {config.SUPPORT_CONTACT} if this persists.")
        return 1

    log_message(f"Step 2: Fetching list of available videos from {date_from} to {date_to} UTC...")
    params = {
        "locationCode": config.get_location_code(),
        "deviceCategoryCode": "VIDEOCAM",
        "extension": "mp4",
        "dateFrom": date_from,
        "dateTo": date_to,
    }
    filenames = onc.getArchivefile(params).get("files", [])
    if not filenames:
        log_message("WARNING: No new files found for yesterday on the server. "
                    "Display will loop existing video.")
        return 0

    log_message(f"Step 3: Found {len(filenames)} files on server. Starting background downloads...")
    if test:
        filenames = sorted(filenames)[:TEST_CLIPS]
    min_clips = TEST_CLIPS if test else MIN_CLIPS

    def download(name):
        try:
            onc.downloadArchivefile(name, overwrite=True)
        except Exception:
            pass  # missing files are caught by the count check below

    with concurrent.futures.ThreadPoolExecutor(max_workers=DOWNLOAD_WORKERS) as pool:
        list(pool.map(download, filenames))

    log_message("Step 4: Downloads complete. Validating files...")
    clips = []
    for path in glob.glob(os.path.join(config.DOWNLOAD_DIR, "**", "*.mp4"), recursive=True):
        start = clip_start_time(path)
        if start is None:
            log_message(f"WARNING: Could not read a timestamp from {os.path.basename(path)}; skipping it.")
            continue
        clips.append((start, path))
    clips.sort()

    if len(clips) < min_clips:
        log_message(f"WARNING: Only {len(clips)} of expected files successfully downloaded. "
                    "Minimum threshold not met.")
        log_message("Aborting update. Display will continue to loop the current video.")
        shutil.rmtree(config.DOWNLOAD_DIR, ignore_errors=True)
        return 0

    log_message("Step 5: File count verified. Generating dynamic subtitles (WebVTT)...")
    unique_id = datetime.now(config.LOCAL_TZ).strftime("%H%M%S")
    tag = TEST_TAG if test else ""
    final_video = f"video_{date_label}_{unique_id}{tag}.mp4"
    final_vtt = f"timestamps_{date_label}_{unique_id}{tag}.vtt"

    vtt_lines = ["WEBVTT", ""]
    concat_lines = []
    for i, (start, path) in enumerate(clips):
        concat_path = path.replace("\\", "/").replace("'", "'\\''")
        concat_lines.append(f"file '{concat_path}'")
        vtt_lines += [
            f"{format_vtt_time(i * CLIP_SECONDS)} --> {format_vtt_time((i + 1) * CLIP_SECONDS)}",
            str(int(start.timestamp() * 1000)),
            "",
        ]

    list_file = os.path.join(config.WORK_DIR, "ffmpeg_list.txt")
    stitched = os.path.join(config.WORK_DIR, "stitched.mp4")
    with open(list_file, "w", encoding="utf-8") as f:
        f.write("\n".join(concat_lines) + "\n")

    log_message("Step 6: Stitching videos together via FFmpeg (this may take a few minutes)...")
    import imageio_ffmpeg
    result = subprocess.run(
        [imageio_ffmpeg.get_ffmpeg_exe(), "-y", "-hide_banner", "-loglevel", "error",
         "-f", "concat", "-safe", "0", "-i", list_file, "-c", "copy", stitched],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        creationflags=CREATE_NO_WINDOW,
    )
    if result.returncode != 0:
        details = " | ".join(result.stderr.strip().splitlines()[-3:])
        log_message(f"ERROR: FFmpeg could not stitch the videos. Details: {details}. "
                    "Display will continue to loop the current video.")
        return 1

    log_message("Step 7: Video stitched successfully. Finalizing files and cleaning up hard drive...")
    previous_video, previous_vtt = read_playlist()
    os.replace(stitched, os.path.join(config.MEDIA_DIR, final_video))
    write_text_atomic(os.path.join(config.MEDIA_DIR, final_vtt), "\n".join(vtt_lines))
    write_text_atomic(config.PLAYLIST_FILE, f"{final_video},{final_vtt}")

    # Keep the previous video for now: the browser may still be playing it.
    remove_old_media(keep={final_video, final_vtt, previous_video, previous_vtt})
    shutil.rmtree(config.DOWNLOAD_DIR, ignore_errors=True)
    try:
        os.remove(list_file)
    except OSError:
        pass

    log_message(f"SUCCESS: {len(clips)} videos downloaded and will be added to the display "
                "within a minute.")
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--force", action="store_true",
                        help="download again even if yesterday's video is already on display")
    parser.add_argument("--test", action="store_true",
                        help=f"quick test: download only {TEST_CLIPS} clips")
    args = parser.parse_args()

    os.chdir(config.ROOT)
    if not acquire_lock():
        log_message("Another video update is already running. Skipping this one.")
        return 0
    try:
        return run_update(args.force, args.test or config.is_test_mode())
    except Exception as e:
        log_message(f"ERROR: Process crashed unexpectedly. Details: {e}. "
                    f"Please email {config.SUPPORT_CONTACT} with this message.")
        return 1
    finally:
        release_lock()


if __name__ == "__main__":
    sys.exit(main())
