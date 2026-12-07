"""Keeps each observatory's looping video current: one new video per day, made on start.

launch.py runs this every time a start shortcut is clicked. The saved video's file name
says when its newest footage was recorded (local time), e.g.

    web_display/media/china_creek/video_2026-12-05_1400.mp4

and the rule is:
  * the newest saved video is from today      -> show it; nothing is downloaded
  * it's from yesterday or earlier (or none)  -> try to make a new one:
        1. ask ONC for the most recent clips (about one 5-minute clip per hour),
        2. download the newest clip and show it straight away, looping, with its
           timestamps,
        3. download the 23 clips before it, stitch all 24 into a new saved video and
           show that; it loops from then on
  * a new video can't be made (no internet, ONC has nothing newer, too few clips,
    stitching fails)                          -> show the last saved video again

Downloaded clips are kept in work/clips/<id>/ and reused, so making a video again soon
after only downloads the clips that are new. Clips are written to disk as they download
(a few at a time), and each is kept as soon as it's complete: if the display is closed
part-way, the next start only downloads the clips that hadn't finished.

It can also be run on its own:

    .venv\\Scripts\\python.exe update_video.py --observatory china_creek          (Mac: .venv/bin/python3 ...)
    .venv\\Scripts\\python.exe update_video.py --observatory folger_pinnacle --force   (make a new one even if today's exists)
    .venv\\Scripts\\python.exe update_video.py --observatory folger_pinnacle --test    (quick test: newest 2 clips only)

Observatories are listed in web_display/observatories.json; without --observatory the
default one is used. Each has its own folder (web_display/media/<id>/), so two can run
at the same time.

The ONC API token is read from the .env file (see .env.example). TEST_MODE=yes in .env
turns on test mode for every run, including ones started by the desktop shortcuts.
Test videos are saved as test_<date>_<time>.mp4 and never count as the day's video.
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

import requests

import config

CLIP_COUNT = 24           # the newest clip plus the 23 before it
LOOKBACK = timedelta(hours=30)  # how far back to ask ONC for clips (a little over a day, for gaps)
MIN_CLIPS = 12            # fewer clips than this and a new video isn't made
TEST_CLIPS = 2            # test mode uses only the newest clips
CLIP_SECONDS = 300        # each ONC archive clip is about 5 minutes long
DOWNLOAD_URL = "https://data.oceannetworks.ca/api/archivefile/download"
# Clips downloaded at the same time. The total time is set by the internet connection
# (measured: 1, 4 or 12 at once all ran at the same speed), so a few is enough, and
# fewer at once means each clip finishes, and is kept, sooner.
DOWNLOAD_WORKERS = 4
DOWNLOAD_CHUNK = 1 << 20       # write to disk every 1 MB
CREATE_NO_WINDOW = config.NO_WINDOW   # no console window for FFmpeg on Windows
ONC_TIME = "%Y-%m-%dT%H:%M:%S.000Z"
NAME_TIME = "%Y-%m-%d_%H%M"     # local time of the newest clip, used in file names
CLIP_TIME_RE = re.compile(r"(\d{8}T\d{6})")
SAVED_RE = re.compile(r"^(video|test)_(\d{4}-\d{2}-\d{2}_\d{4})\.mp4$")

# Files in web_display/media/<id>/:
#   video_<date>_<time>.mp4/.vtt   saved videos of 24 stitched clips
#   test_<date>_<time>.mp4/.vtt    test mode
#   clip_<date>_<time>.mp4/.vtt    the newest clip on its own, shown while a video is made
#   playlist.txt                   which of them the page plays
MEDIA_PATTERNS = ("video_*", "test_*", "clip_*", "day_*", "timestamps_*")


class Clip:
    def __init__(self, filename, size, folder):
        self.name = filename
        self.size = size
        self.path = os.path.join(folder, filename)
        self.start = clip_start_time(filename)

    def cached(self):
        """Already downloaded completely (a half-finished download has the wrong size)."""
        try:
            return os.path.getsize(self.path) == self.size if self.size else os.path.exists(self.path)
        except OSError:
            return False

    def local(self):
        return self.start.astimezone(config.LOCAL_TZ)

    def local_time(self):
        return self.local().strftime("%b %d, %I:%M %p")


class Saved:
    """A saved video in the media folder."""

    def __init__(self, video, kind, time):
        self.video = video
        self.vtt = os.path.splitext(video)[0] + ".vtt"
        self.kind = kind
        self.time = time

    def describe(self):
        return f"{self.video} (newest footage {self.time:%b %d, %I:%M %p})"


class Update:
    """One run for one observatory."""

    def __init__(self, observatory):
        self.obs = observatory
        self.paths = config.observatory_paths(observatory["id"])

    def log(self, message):
        config.log_message(f"[{self.obs['mapLabel']}] {message}")

    # --- Run only one at a time per observatory -----------------------------------
    def acquire_lock(self):
        """Creates the lock file. Returns False if another run is still going."""
        lock = self.paths.lock
        os.makedirs(os.path.dirname(lock), exist_ok=True)
        for _ in range(2):
            try:
                fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                try:
                    with open(lock) as f:
                        owner = int(f.read().strip() or 0)
                except (OSError, ValueError):
                    owner = 0
                if config.pid_alive(owner):
                    return False
                # Left behind by a run that was stopped part-way: take it over.
                try:
                    os.remove(lock)
                except OSError:
                    return False
                continue
            os.write(fd, str(os.getpid()).encode())
            os.close(fd)
            return True
        return False

    def release_lock(self):
        try:
            os.remove(self.paths.lock)
        except OSError:
            pass

    # --- Saved videos and the playlist ------------------------------------------------
    def latest_saved(self, kind):
        """The newest saved video of this kind ("video" or "test") that has its
        timestamps file, or None."""
        found = []
        for path in glob.glob(os.path.join(self.paths.media, f"{kind}_*.mp4")):
            match = SAVED_RE.match(os.path.basename(path))
            if not match:
                continue
            saved = Saved(os.path.basename(path), match.group(1),
                          datetime.strptime(match.group(2), NAME_TIME))
            if os.path.exists(os.path.join(self.paths.media, saved.vtt)):
                found.append(saved)
        return max(found, key=lambda s: s.time) if found else None

    def show(self, video, vtt):
        """Points the playlist (what the page plays) at a video, if it isn't already."""
        wanted = f"{video},{vtt}"
        try:
            with open(self.paths.playlist, encoding="utf-8") as f:
                if f.read().strip() == wanted:
                    return
        except OSError:
            pass
        os.makedirs(self.paths.media, exist_ok=True)
        write_text_atomic(self.paths.playlist, wanted)

    def show_newest_clip(self, clip):
        """Shows one clip on its own (the page loops it) while the new video is made."""
        video = f"clip_{clip.local():{NAME_TIME}}.mp4"
        target = os.path.join(self.paths.media, video)
        if not os.path.exists(target):
            try:
                os.link(clip.path, target)          # no copy needed: same file, second name
            except OSError:
                shutil.copy2(clip.path, target)
        vtt = os.path.splitext(video)[0] + ".vtt"
        write_text_atomic(os.path.join(self.paths.media, vtt), build_vtt([clip]))
        self.show(video, vtt)

    def remove_old_media(self, keep):
        """Deletes other videos/timestamp files, keeping the names in `keep`."""
        for pattern in MEDIA_PATTERNS:
            for path in glob.glob(os.path.join(self.paths.media, pattern)):
                if os.path.basename(path) not in keep:
                    try:
                        os.remove(path)
                    except OSError:
                        pass  # still being played; it will be removed next time

    # --- The rule ---------------------------------------------------------------------
    def run(self, force, test):
        kind = "test" if test else "video"
        saved = self.latest_saved(kind)
        today = datetime.now(config.LOCAL_TZ).date()

        if saved and saved.time.date() == today and not force:
            self.log(f"Today's video is already saved: {saved.describe()}. Showing it.")
            self.show(saved.video, saved.vtt)
            return 0

        if not saved:
            self.log("No saved video yet: making one.")
        elif force:
            self.log("Making a new video (--force).")
        else:
            self.log(f"The saved video is from {saved.time:%b %d}, not today: making a new one.")
        try:
            made = self.make_video(kind, test, saved, force)
        except Exception as e:
            self.log(f"ERROR: Making the new video failed. Details: {e}.")
            made = False

        if not made:
            if saved:
                self.log(f"Showing the last saved video instead: {saved.describe()}.")
                self.show(saved.video, saved.vtt)
            else:
                self.log("There's no saved video to fall back on yet; the screen keeps "
                         "whatever it is showing.")
        return 0

    def make_video(self, kind, test, saved, force=False):
        """Makes and shows a new saved video. Returns False if that isn't possible."""
        p = self.paths
        token = config.get_token()
        if not token:
            self.log("ERROR: No ONC API token set. Open the .env file in the BMSCDisplay folder "
                     "and paste your token after ONC_TOKEN=")
            return False

        os.makedirs(p.media, exist_ok=True)
        try:
            clips = self.recent_clips(token, test)
        except Exception as e:
            self.log(f"ERROR: Could not get the list of videos from ONC. Details: {e}. "
                     f"Please email {config.SUPPORT_CONTACT} if this persists.")
            return False
        min_clips = TEST_CLIPS if test else MIN_CLIPS

        if not clips:
            self.log("WARNING: ONC has no recent video.")
            return False
        newest = clips[-1]
        video = f"{kind}_{newest.local():{NAME_TIME}}.mp4"
        if saved and saved.video == video and not force:
            self.log(f"ONC has nothing newer than the saved video (newest clip {newest.local_time()}).")
            return False
        if len(clips) < min_clips:
            self.log(f"WARNING: ONC only has {len(clips)} recent clips (at least {min_clips} needed).")
            return False

        self.log("--------------------------------------------------")
        self.log(f"MAKING A NEW VIDEO OF THE NEWEST {len(clips)} CLIPS "
                 f"({self.obs['name']}, {self.obs['locationCode']})")
        if test:
            self.log(f"TEST MODE: only the newest {TEST_CLIPS} clips "
                     "(turn off by removing TEST_MODE from .env).")
        self.log(f"Step 1: Using {len(clips)} clips from {clips[0].local_time()} to {newest.local_time()}.")

        self.prune_cache(clips)

        self.log(f"Step 2: Getting the newest clip ({newest.local_time()}) to show straight away...")
        if self.fetch(token, newest):
            self.show_newest_clip(newest)
            self.log("Showing the newest 5-minute clip on a loop while the rest download.")
        else:
            self.log("WARNING: Could not download the newest clip; carrying on with the rest.")

        self.log("Step 3: Downloading the clips before it...")
        ready = self.download_missing(token, clips)
        self.log(f"Step 4: {len(ready)} of {len(clips)} clips downloaded.")
        if len(ready) < min_clips:
            self.log(f"WARNING: Not enough clips downloaded to make the video (at least {min_clips} needed).")
            return False

        self.log("Step 5: Stitching the clips together via FFmpeg (this may take a few minutes)...")
        with open(p.concat_list, "w", encoding="utf-8") as f:
            for c in ready:
                f.write("file '" + c.path.replace("\\", "/").replace("'", "'\\''") + "'\n")
        import imageio_ffmpeg
        result = subprocess.run(
            [imageio_ffmpeg.get_ffmpeg_exe(), "-y", "-hide_banner", "-loglevel", "error",
             "-f", "concat", "-safe", "0", "-i", p.concat_list, "-c", "copy", p.stitched],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            creationflags=CREATE_NO_WINDOW,
        )
        try:
            os.remove(p.concat_list)
        except OSError:
            pass
        if result.returncode != 0:
            details = " | ".join(result.stderr.strip().splitlines()[-3:])
            self.log(f"ERROR: FFmpeg could not stitch the videos. Details: {details}.")
            return False

        self.log(f"Step 6: Saving {video} and putting it on screen...")
        on_screen = read_playlist_names(p.playlist)
        vtt = os.path.splitext(video)[0] + ".vtt"
        os.replace(p.stitched, os.path.join(p.media, video))
        write_text_atomic(os.path.join(p.media, vtt), build_vtt(ready))
        self.show(video, vtt)
        # Older saved videos go; whatever was on screen until now is kept until next
        # time, because the browser may still be playing it.
        self.remove_old_media(keep={video, vtt, *on_screen})

        self.log(f"SUCCESS: {len(ready)} clips ({ready[0].local_time()} to {newest.local_time()}) "
                 "saved and on display within a minute.")
        return True

    # --- Clips (also used by make_usb_video.py) ----------------------------------------
    def recent_clips(self, token, test=False):
        """The newest 24 clips ONC has (newest 2 in test mode), oldest first. Raises if
        ONC can't be reached."""
        os.makedirs(self.paths.clips, exist_ok=True)
        # Download folder used by older versions; clips are now kept in work/clips/.
        shutil.rmtree(os.path.join(config.WORK_DIR, "downloads", self.obs["id"]), ignore_errors=True)
        from onc import ONC
        onc = ONC(token, outPath=self.paths.clips)
        now = datetime.now(timezone.utc)
        files = onc.getArchivefile({
            "locationCode": self.obs["locationCode"],
            "deviceCategoryCode": "VIDEOCAM",
            "extension": "mp4",
            "dateFrom": (now - LOOKBACK).strftime(ONC_TIME),
            "dateTo": now.strftime(ONC_TIME),
            "returnOptions": "all",
        }).get("files", [])
        clips = []
        for f in files:
            name, size = (f.get("filename"), f.get("fileSize")) if isinstance(f, dict) else (f, None)
            clip = Clip(name, size, self.paths.clips)
            if clip.start is None:
                self.log(f"WARNING: Could not read a timestamp from {name}; skipping it.")
                continue
            clips.append(clip)
        clips.sort(key=lambda c: c.start)
        return clips[-(TEST_CLIPS if test else CLIP_COUNT):]   # the newest clip and the ones before it

    def prune_cache(self, clips):
        """Deletes saved clips that are no longer among `clips`, and half-finished
        downloads (.part), which can't be continued."""
        wanted = {c.name for c in clips}
        for path in glob.glob(os.path.join(self.paths.clips, "*")):
            if os.path.basename(path) not in wanted:
                try:
                    os.remove(path)
                except OSError:
                    pass

    def download_missing(self, token, clips):
        """Downloads the clips that aren't saved yet (a few at a time). Returns the
        clips that are ready, oldest first."""
        missing = [c for c in clips if not c.cached()]
        self.log(f"   {len(missing)} to download, {len(clips) - len(missing)} already saved from earlier.")
        done = 0
        with concurrent.futures.ThreadPoolExecutor(max_workers=DOWNLOAD_WORKERS) as pool:
            for ok in pool.map(lambda c: self.fetch(token, c), missing):
                done += ok
                if done and done % 6 == 0 and ok:
                    self.log(f"   {done} of {len(missing)} downloaded...")
        return [c for c in clips if c.cached()]

    def fetch(self, token, clip):
        """Downloads one clip unless it's already saved. Returns True if it's ready.

        The clip is written to disk as it arrives (so memory use stays small), into a
        .part file that only gets the clip's real name once it's complete and the right
        size. A clip that was cut off part-way is never mistaken for a finished one."""
        if clip.cached():
            return True
        part = clip.path + ".part"
        try:
            with requests.get(DOWNLOAD_URL, params={"token": token, "filename": clip.name},
                              stream=True, timeout=60) as response:
                response.raise_for_status()
                with open(part, "wb") as f:
                    for chunk in response.iter_content(DOWNLOAD_CHUNK):
                        f.write(chunk)
            if clip.size and os.path.getsize(part) != clip.size:
                raise IOError(f"incomplete download of {clip.name}")
            os.replace(part, clip.path)
        except Exception as e:
            self.log(f"WARNING: Could not download {clip.name}: {e}")
            try:
                os.remove(part)
            except OSError:
                pass
        return clip.cached()


# --- Helpers ----------------------------------------------------------------------
def read_playlist_names(path):
    try:
        with open(path, encoding="utf-8") as f:
            return [n for n in f.read().strip().split(",") if n]
    except OSError:
        return []


def clip_start_time(filename):
    """UTC start time from an ONC clip name such as CAMERA_20261120T000000.000Z.mp4."""
    match = CLIP_TIME_RE.search(os.path.basename(filename or ""))
    if not match:
        return None
    return datetime.strptime(match.group(1), "%Y%m%dT%H%M%S").replace(tzinfo=timezone.utc)


def format_vtt_time(seconds):
    hours, remainder = divmod(int(seconds), 3600)
    minutes, secs = divmod(remainder, 60)
    return f"{hours:02}:{minutes:02}:{secs:02}.000"


def build_vtt(clips):
    """Timestamps track: one cue per clip holding its real start time (ms since 1970, UTC)."""
    lines = ["WEBVTT", ""]
    for i, clip in enumerate(clips):
        lines += [
            f"{format_vtt_time(i * CLIP_SECONDS)} --> {format_vtt_time((i + 1) * CLIP_SECONDS)}",
            str(int(clip.start.timestamp() * 1000)),
            "",
        ]
    return "\n".join(lines)


def write_text_atomic(path, text):
    """Writes a file so the web page never sees it half-written."""
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(text)
    os.replace(tmp, path)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--observatory", help="id from web_display/observatories.json (default: the default one)")
    parser.add_argument("--force", action="store_true",
                        help="make a new video even if today's is already saved")
    parser.add_argument("--test", action="store_true",
                        help=f"quick test: use only the newest {TEST_CLIPS} clips")
    args = parser.parse_args()

    os.chdir(config.ROOT)
    try:
        observatory = config.get_observatory(args.observatory)
    except KeyError:
        config.log_message(f"ERROR: Unknown observatory '{args.observatory}'. "
                           "Check web_display/observatories.json.")
        return 1

    update = Update(observatory)
    if not update.acquire_lock():
        update.log("Already making a video for this observatory. Leaving it to finish.")
        return 0
    try:
        return update.run(args.force, args.test or config.is_test_mode())
    except Exception as e:
        update.log(f"ERROR: Process crashed unexpectedly. Details: {e}. "
                   f"Please email {config.SUPPORT_CONTACT} with this message.")
        return 1
    finally:
        update.release_lock()


if __name__ == "__main__":
    sys.exit(main())
