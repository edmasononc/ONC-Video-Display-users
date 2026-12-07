"""Makes a video file for a TV with no computer attached: copy it to a USB stick and
play it on a loop with the TV's media player.

    make_usb_folger_pinnacle_windows.bat / make_usb_folger_pinnacle_mac.command
        ->   analog_view\\usb\\Folger_Pinnacle_2026-12-07_1500.mp4

It uses the newest 24 clips (the same clips the live view uses, fetched by
common/onc_clips.py into work\\clips\\), and burns into the picture what the live view's
web page normally draws on top of the video: the observatory name with a running clock,
the ONC logo and the map with its markers (taken from live_view/web_display/). The result
is a plain 1920x1080 H.264 MP4 under 4 GB, which TVs' USB players can play. The live
view isn't needed and isn't affected.

From the BMSCDisplay folder:

    .venv\\Scripts\\python.exe analog_view\\make_usb_video.py --observatory folger_pinnacle
    ... --observatory folger_pinnacle --test   (newest 2 clips only)
    (Mac: .venv/bin/python3 analog_view/make_usb_video.py ...)

Each clip is encoded separately and kept in work\\usb\\<id>\\, so making the file again
later only encodes clips that are new. The file name says when its newest footage was
recorded (local time).
"""
import argparse
import glob
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
from datetime import datetime

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "common"))

import config  # noqa: E402
from onc_clips import CREATE_NO_WINDOW, MIN_CLIPS, NAME_TIME, TEST_CLIPS, ClipStore  # noqa: E402

WIDTH, HEIGHT = 1920, 1080
USB_DIR = config.USB_DIR
FAT32_LIMIT = 4 * 1024 ** 3 - 1      # biggest file a FAT32 USB stick can hold
# The page uses Segoe UI (Windows); a Mac doesn't have it, so Arial is used there.
if config.IS_WINDOWS:
    FONT_DIR = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")
    FONT_REGULAR, FONT_BOLD, FONT_SEMIBOLD = "segoeui.ttf", "segoeuib.ttf", "seguisb.ttf"
else:
    FONT_DIR = "/System/Library/Fonts/Supplemental"
    FONT_REGULAR, FONT_BOLD, FONT_SEMIBOLD = "Arial.ttf", "Arial Bold.ttf", "Arial Bold.ttf"
CLOCK_FORMAT = r"%b %d - %Y - %I\:%M\:%S %p"   # like the page: "Dec 04 - 2026 - 12:00:16 AM"
CLOCK_SAMPLE = "Dec 04 - 2026 - 12:00:16 AM MST"

# H.264 settings: a 2-hour video stays well under 4 GB (about 3.5 Mbit/s at most),
# and every clip is encoded the same way so they can be joined without re-encoding.
VIDEO_ARGS = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
              "-maxrate", "3500k", "-bufsize", "7000k", "-pix_fmt", "yuv420p",
              "-profile:v", "high", "-level", "4.1", "-r", "30", "-g", "60", "-an",
              "-color_range", "tv", "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709"]

# Same look as the live view's web page (live_view/web_display/index.html) at 1920x1080
CARD_FILL = (0, 0, 0, 191)           # rgba(0, 0, 0, 0.75)
ACCENT = (85, 156, 190, 255)         # #559cbe
LABEL_FILL = (0, 0, 0, 179)          # rgba(0, 0, 0, 0.7)
HERE_COLOUR = (255, 179, 71, 255)    # #ffb347
OBS_COLOUR = (255, 107, 107, 255)    # #ff6b6b
WHITE = (255, 255, 255, 255)


class UsbVideo:
    def __init__(self, observatory):
        self.obs = observatory
        self.update = ClipStore(observatory)
        self.work = os.path.join(config.WORK_DIR, "usb", observatory["id"])

    def log(self, message):
        config.log_message(f"[{self.obs['mapLabel']}] USB: {message}")

    # --- The picture laid over the video ---------------------------------------------
    def draw_overlay(self, path):
        """Draws the map card, logo and name box as a transparent 1920x1080 picture.
        Returns where the clock goes (it's drawn per clip, because it changes)."""
        from PIL import Image, ImageDraw, ImageFont

        for name in {FONT_REGULAR, FONT_BOLD, FONT_SEMIBOLD}:
            if not os.path.exists(os.path.join(FONT_DIR, name)):
                raise RuntimeError(f"the font {os.path.join(FONT_DIR, name)} isn't on this computer")

        def font(name, size):
            return ImageFont.truetype(os.path.join(FONT_DIR, name), size)

        def card(draw, box):
            """A dark rounded box with the blue left edge, like the page's widgets."""
            x0, y0, x1, y1 = box
            draw.rounded_rectangle(box, radius=8, fill=ACCENT)
            draw.rounded_rectangle((x0 + 5, y0, x1, y1), radius=8, fill=CARD_FILL,
                                   corners=(False, True, True, False))

        img = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
        draw = ImageDraw.Draw(img)

        # Map card, top left (as on the page at 1920x1080: 326 px wide map, 12 px padding)
        with open(os.path.join(config.WEB_ROOT, "map.json"), encoding="utf-8") as f:
            map_info = json.load(f)
        map_png = Image.open(os.path.join(config.WEB_ROOT, "map.png")).convert("RGBA")
        map_w = 326
        map_h = round(map_w * map_png.height / map_png.width)
        x0, y0 = 50, 40
        mx, my = x0 + 5 + 12, y0 + 12
        card(draw, (x0, y0, mx + map_w + 12, my + map_h + 12))
        mask = Image.new("L", (map_w, map_h), 0)
        ImageDraw.Draw(mask).rounded_rectangle((0, 0, map_w - 1, map_h - 1), radius=4, fill=255)
        img.paste(map_png.resize((map_w, map_h), Image.LANCZOS), (mx, my), mask)

        # Markers: BMSC and this observatory (labels go on their own layer so their
        # see-through background blends over the map)
        labels = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
        label_draw = ImageDraw.Draw(labels)
        label_font = font(FONT_SEMIBOLD, 14)
        for place in map_info["places"]:
            if place["id"] not in ("here", self.obs["id"]):
                continue
            cx, cy = mx + place["x"] * map_w, my + place["y"] * map_h
            colour = HERE_COLOUR if place["id"] == "here" else OBS_COLOUR
            draw.ellipse((cx - 8, cy - 8, cx + 8, cy + 8), fill=WHITE)
            draw.ellipse((cx - 6, cy - 6, cx + 6, cy + 6), fill=colour)
            w = label_draw.textlength(place["label"], font=label_font) + 16
            h = 23
            side = place.get("labelSide", "right")
            if side == "left":
                box = (cx - 15 - w, cy - h / 2, cx - 15, cy + h / 2)
            elif side == "below":
                box = (cx - w / 2, cy + 13, cx + w / 2, cy + 13 + h)
            else:
                box = (cx + 15, cy - h / 2, cx + 15 + w, cy + h / 2)
            label_draw.rounded_rectangle(box, radius=4, fill=LABEL_FILL)
            label_draw.text((box[0] + 8, (box[1] + box[3]) / 2), place["label"],
                            font=label_font, fill=WHITE, anchor="lm")
        img = Image.alpha_composite(img, labels)
        draw = ImageDraw.Draw(img)

        # ONC logo, top right (150 px wide, 40 px from the edges)
        logo = Image.open(os.path.join(config.WEB_ROOT, "ONC_logo.png")).convert("RGBA")
        logo = logo.resize((150, round(150 * logo.height / logo.width)), Image.LANCZOS)
        img.alpha_composite(logo, (WIDTH - 40 - 150, 40))

        # Name box, bottom left (the clock line is drawn per clip by FFmpeg)
        name_font, clock_font = font(FONT_BOLD, 28), font(FONT_REGULAR, 18)
        text_w = max(draw.textlength(self.obs["name"], font=name_font),
                     draw.textlength(CLOCK_SAMPLE, font=clock_font))
        box_h = 110
        bx0, by0 = 50, HEIGHT - 60 - box_h
        card(draw, (bx0, by0, bx0 + 5 + 30 + text_w + 30, by0 + box_h))
        draw.text((bx0 + 35, by0 + 20 + 18), self.obs["name"], font=name_font, fill=WHITE, anchor="lm")
        img.save(path)
        return bx0 + 35, by0 + 20 + 37 + 8 + 2   # top-left of the clock text

    # --- Encoding ------------------------------------------------------------------
    def encode_clip(self, ffmpeg, clip, overlay, clock_xy, target):
        """One clip at 1920x1080 with the overlay and a running clock burned in."""
        local = clip.start.astimezone(config.LOCAL_TZ)
        local_epoch = int(clip.start.timestamp() + local.utcoffset().total_seconds())
        text_file = target + ".clock.txt"
        with open(text_file, "w", encoding="utf-8") as f:
            f.write(f"%{{pts:gmtime:{local_epoch}:{CLOCK_FORMAT}}} {local.tzname()}")
        filter_file = target + ".filter.txt"
        font_path = ffmpeg_path(os.path.join(FONT_DIR, FONT_REGULAR))
        with open(filter_file, "w", encoding="utf-8") as f:
            f.write(
                # The cameras record "full range" colour; TVs expect standard (limited) range.
                f"[0:v]scale={WIDTH}:{HEIGHT}:flags=lanczos:in_range=full:out_range=tv,setsar=1[v];"
                f"[v][1:v]overlay=0:0,"
                f"drawtext=fontfile='{font_path}':textfile='{ffmpeg_path(text_file)}':expansion=normal:"
                f"fontsize=18:fontcolor=0xE0E0E0:x={clock_xy[0]}:y={clock_xy[1]}[out]"
            )
        partial = target + ".part.mp4"
        result = subprocess.run(
            [ffmpeg, "-y", "-hide_banner", "-loglevel", "error", "-i", clip.path, "-i", overlay,
             "-filter_complex_script", filter_file, "-map", "[out]", *VIDEO_ARGS, partial],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            creationflags=CREATE_NO_WINDOW,
        )
        for temp in (text_file, filter_file):
            try:
                os.remove(temp)
            except OSError:
                pass
        if result.returncode != 0:
            try:
                os.remove(partial)
            except OSError:
                pass
            raise RuntimeError(" | ".join(result.stderr.strip().splitlines()[-3:]))
        os.replace(partial, target)

    # --- The whole job ------------------------------------------------------------
    def make(self, test=False):
        token = config.get_token()
        if not token:
            self.log("ERROR: No ONC API token set. Open the .env file in the BMSCDisplay folder "
                     "and paste your token after ONC_TOKEN=")
            return None

        # Share the display's lock, so a display downloading clips at the same time
        # doesn't delete ones this needs (or the other way round).
        waited = False
        while not self.update.acquire_lock():
            if not waited:
                self.log("The display is downloading clips right now; waiting for it to finish...")
                waited = True
            time.sleep(10)

        source = os.path.join(self.work, "source")
        try:
            self.log(f"Step 1: Getting the newest clips for {self.obs['name']}...")
            try:
                clips = self.update.recent_clips(token, test)
            except Exception as e:
                self.log(f"WARNING: Could not reach ONC ({e}); using the clips already saved.")
                clips = self.update.saved_clips(test)
            self.update.prune_cache(clips)
            ready = self.update.download_missing(token, clips)
            if len(ready) < (TEST_CLIPS if test else MIN_CLIPS):
                self.log(f"ERROR: Only {len(ready)} clips available; not enough to make the video.")
                return None
            # Second names for the clips, so they stay put while they're encoded even if
            # the display tidies its saved clips in the meantime.
            shutil.rmtree(source, ignore_errors=True)
            os.makedirs(source)
            for clip in ready:
                link = os.path.join(source, clip.name)
                try:
                    os.link(clip.path, link)
                except OSError:
                    shutil.copy2(clip.path, link)
                clip.path = link
        finally:
            self.update.release_lock()

        import imageio_ffmpeg
        ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
        os.makedirs(self.work, exist_ok=True)
        overlay = os.path.join(self.work, "overlay.png")
        clock_xy = self.draw_overlay(overlay)

        # Encoded clips are reused while the overlay and settings stay the same.
        with open(overlay, "rb") as f:
            version = hashlib.sha1(f.read() + " ".join(VIDEO_ARGS).encode() + CLOCK_FORMAT.encode()).hexdigest()[:10]
        # Tidy up: encoded clips made with an older overlay or settings, and (on a full
        # run) clips that are no longer among the newest. A test run leaves the full
        # run's clips alone.
        encoded_names = {f"{c.start:%Y%m%dT%H%M%S}_{version}.mp4" for c in ready}
        for path in glob.glob(os.path.join(self.work, "*.mp4")):
            name = os.path.basename(path)
            if name in encoded_names:
                continue
            if test and name.endswith(f"_{version}.mp4"):
                continue
            os.remove(path)

        self.log(f"Step 2: Adding the name, clock, logo and map to {len(ready)} clips "
                 "(this is the slow part)...")
        started = time.time()
        parts = []
        for i, clip in enumerate(ready, 1):
            target = os.path.join(self.work, f"{clip.start:%Y%m%dT%H%M%S}_{version}.mp4")
            parts.append(target)
            if os.path.exists(target):
                self.log(f"   {i} of {len(ready)}: {clip.local_time()} (already done earlier)")
                continue
            self.encode_clip(ffmpeg, clip, overlay, clock_xy, target)
            self.log(f"   {i} of {len(ready)}: {clip.local_time()} done "
                     f"({(time.time() - started) / 60:.0f} min so far)")
        shutil.rmtree(source, ignore_errors=True)

        self.log("Step 3: Joining the clips into one file...")
        os.makedirs(USB_DIR, exist_ok=True)
        prefix = self.obs["name"].replace(" Observatory", "").replace(" ", "_")
        newest = ready[-1].start.astimezone(config.LOCAL_TZ)
        name = f"{prefix}_{newest:{NAME_TIME}}{'_TEST' if test else ''}.mp4"
        output = os.path.join(USB_DIR, name)
        concat_list = os.path.join(self.work, "concat.txt")
        with open(concat_list, "w", encoding="utf-8") as f:
            for part in parts:
                f.write("file '" + part.replace("\\", "/").replace("'", "'\\''") + "'\n")
        result = subprocess.run(
            [ffmpeg, "-y", "-hide_banner", "-loglevel", "error", "-f", "concat", "-safe", "0",
             "-i", concat_list, "-c", "copy", "-movflags", "+faststart", output + ".part.mp4"],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            creationflags=CREATE_NO_WINDOW,
        )
        os.remove(concat_list)
        if result.returncode != 0:
            self.log("ERROR: Could not join the clips: " + " | ".join(result.stderr.strip().splitlines()[-3:]))
            return None
        os.replace(output + ".part.mp4", output)

        # Only the newest file per observatory is kept in usb\ (a test file only
        # replaces an older test file, never the real one).
        for old in glob.glob(os.path.join(USB_DIR, f"{prefix}_*.mp4")):
            if old.endswith("_TEST.mp4") != test:
                continue
            if os.path.abspath(old) != os.path.abspath(output):
                try:
                    os.remove(old)
                except OSError:
                    pass

        size = os.path.getsize(output)
        self.log(f"SUCCESS: {output} ({size / 1e9:.2f} GB, {len(ready)} clips from "
                 f"{ready[0].local_time()} to {ready[-1].local_time()}).")
        if size > FAT32_LIMIT:
            self.log("WARNING: The file is over 4 GB. Format the USB stick as exFAT, "
                     "not FAT32, or it won't fit.")
        return output


def ffmpeg_path(path):
    """A Windows path written the way FFmpeg filter options need it."""
    return path.replace("\\", "/").replace(":", "\\:")


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--observatory", required=True, help="id from live_view/web_display/observatories.json")
    parser.add_argument("--test", action="store_true", help=f"use only the newest {TEST_CLIPS} clips")
    parser.add_argument("--no-open", action="store_true", help="don't open the folder at the end")
    args = parser.parse_args()

    os.chdir(config.ROOT)
    try:
        observatory = config.get_observatory(args.observatory)
    except KeyError:
        print(f"Unknown observatory '{args.observatory}'. Check live_view/web_display/observatories.json.")
        return 1
    usb = UsbVideo(observatory)
    try:
        output = usb.make(test=args.test)
    except Exception as e:
        usb.log(f"ERROR: Making the USB video failed. Details: {e}. "
                f"Please email {config.SUPPORT_CONTACT} with this message.")
        return 1
    if not output:
        return 1
    print()
    print("Done. Copy this file to a USB stick:")
    print(f"   {output}")
    if not args.no_open:
        if config.IS_WINDOWS:
            subprocess.run(["explorer", "/select,", output])      # File Explorer, file selected
        elif config.IS_MAC:
            subprocess.run(["open", "-R", output])                # Finder, file selected
    return 0


if __name__ == "__main__":
    sys.exit(main())
