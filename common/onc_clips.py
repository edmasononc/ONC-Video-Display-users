"""Getting an observatory's video clips from ONC. Shared by the live view
(live_view/update_video.py) and the analog view (analog_view/make_usb_video.py).

ONC records about one 5-minute clip per hour. The newest 24 are downloaded into
work/clips/<id>/ and kept there, so the next run (by either view) only downloads clips
that are new; clips no longer among the newest 24 are deleted. Clips are written to disk
as they download (a few at a time), and each is kept as soon as it's complete.

Only one run per observatory works on the clips at a time (a lock file in work/).
"""
import concurrent.futures
import glob
import os
import re
import shutil
from datetime import datetime, timedelta, timezone

import requests

import config

CLIP_COUNT = 24           # the newest clip plus the 23 before it
LOOKBACK = timedelta(hours=30)  # how far back to ask ONC for clips (a little over a day, for gaps)
MIN_CLIPS = 12            # fewer clips than this and a video isn't made
TEST_CLIPS = 2            # test mode uses only the newest clips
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


class Clip:
    """One ONC clip and where it's saved."""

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


class ClipStore:
    """One observatory's clips: listing, downloading and the lock."""

    def __init__(self, observatory):
        self.obs = observatory
        self.paths = config.observatory_paths(observatory["id"])

    def log(self, message):
        config.log_message(f"[{self.obs['mapLabel']}] {message}")

    # --- Only one run at a time per observatory ---------------------------------------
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

    # --- Clips ------------------------------------------------------------------------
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

    def saved_clips(self, test=False):
        """The clips already in work/clips/ (for when ONC can't be reached), oldest first."""
        clips = [Clip(os.path.basename(p), None, self.paths.clips)
                 for p in glob.glob(os.path.join(self.paths.clips, "*.mp4"))]
        clips = sorted((c for c in clips if c.start), key=lambda c: c.start)
        return clips[-(TEST_CLIPS if test else CLIP_COUNT):]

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


def clip_start_time(filename):
    """UTC start time from an ONC clip name such as CAMERA_20261120T000000.000Z.mp4."""
    match = CLIP_TIME_RE.search(os.path.basename(filename or ""))
    if not match:
        return None
    return datetime.strptime(match.group(1), "%Y%m%dT%H%M%S").replace(tzinfo=timezone.utc)
