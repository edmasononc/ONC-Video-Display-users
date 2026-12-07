"""Keeps each observatory's looping video current: one new video per day, made on start.

launch.py runs this every time a start shortcut is clicked. The saved video's file name
says when its newest footage was recorded (local time), e.g.

    live_view/web_display/media/china_creek/video_2026-12-05_1400.mp4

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

The clips themselves are fetched by common/onc_clips.py (kept in work/clips/<id>/ and
reused, so making a video again soon after only downloads the clips that are new).

It can also be run on its own, from the BMSCDisplay folder:

    .venv\\Scripts\\python.exe live_view\\update_video.py --observatory china_creek     (Mac: .venv/bin/python3 live_view/update_video.py ...)
    ... --observatory folger_pinnacle --force   (make a new one even if today's exists)
    ... --observatory folger_pinnacle --test    (quick test: newest 2 clips only)

Observatories are listed in live_view/web_display/observatories.json; without
--observatory the default one is used. Each has its own folder
(live_view/web_display/media/<id>/), so two can run at the same time.

The ONC API token is read from the .env file (see .env.example). TEST_MODE=yes in .env
turns on test mode for every run, including ones started by the desktop shortcuts.
Test videos are saved as test_<date>_<time>.mp4 and never count as the day's video.
"""
import argparse
import glob
import os
import re
import shutil
import subprocess
import sys
from datetime import datetime

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "common"))

import config  # noqa: E402
from onc_clips import CREATE_NO_WINDOW, MIN_CLIPS, NAME_TIME, TEST_CLIPS, ClipStore  # noqa: E402

CLIP_SECONDS = 300        # each ONC archive clip is about 5 minutes long
SAVED_RE = re.compile(r"^(video|test)_(\d{4}-\d{2}-\d{2}_\d{4})\.mp4$")

# Files in live_view/web_display/media/<id>/:
#   video_<date>_<time>.mp4/.vtt   saved videos of 24 stitched clips
#   test_<date>_<time>.mp4/.vtt    test mode
#   clip_<date>_<time>.mp4/.vtt    the newest clip on its own, shown while a video is made
#   playlist.txt                   which of them the page plays
MEDIA_PATTERNS = ("video_*", "test_*", "clip_*", "day_*", "timestamps_*")


class Saved:
    """A saved video in the media folder."""

    def __init__(self, video, kind, time):
        self.video = video
        self.vtt = os.path.splitext(video)[0] + ".vtt"
        self.kind = kind
        self.time = time

    def describe(self):
        return f"{self.video} (newest footage {self.time:%b %d, %I:%M %p})"


class Update(ClipStore):
    """One run for one observatory."""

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


# --- Helpers ----------------------------------------------------------------------
def read_playlist_names(path):
    try:
        with open(path, encoding="utf-8") as f:
            return [n for n in f.read().strip().split(",") if n]
    except OSError:
        return []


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
    parser.add_argument("--observatory",
                        help="id from live_view/web_display/observatories.json (default: the default one)")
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
                           "Check live_view/web_display/observatories.json.")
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
