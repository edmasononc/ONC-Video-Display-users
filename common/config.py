"""Shared settings for the BMSC display: folder layout, the .env file and logging.

Your ONC API token lives in the .env file next to this script, not in the code.
The first start creates .env from .env.example and asks for the token.

Works on Windows and macOS.
"""
import ctypes
import json
import os
import signal
import sys
from datetime import datetime
from types import SimpleNamespace
from zoneinfo import ZoneInfo, reset_tzpath

IS_WINDOWS = sys.platform == "win32"
IS_MAC = sys.platform == "darwin"
# Stops helper programs (FFmpeg, the updater) opening a console window on Windows.
NO_WINDOW = 0x08000000 if IS_WINDOWS else 0

# --- Folder layout -----------------------------------------------------------
# BMSCDisplay/
#   common/        this file and the shared clip code
#   live_view/     the browser displays (launch.py, update_video.py, web_display/)
#   analog_view/   the USB video maker (make_usb_video.py, usb/)
#   .env, .venv/, work/, logs/   settings and runtime files, shared by both
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LIVE_DIR = os.path.join(ROOT, "live_view")
ANALOG_DIR = os.path.join(ROOT, "analog_view")

ENV_FILE = os.path.join(ROOT, ".env")
ENV_EXAMPLE_FILE = os.path.join(ROOT, ".env.example")

# Everything under web_display/ is served to the browser. Nothing secret goes here.
WEB_ROOT = os.path.join(LIVE_DIR, "web_display")
OBSERVATORIES_FILE = os.path.join(WEB_ROOT, "observatories.json")
MEDIA_DIR = os.path.join(WEB_ROOT, "media")            # generated videos (not in git)
USB_DIR = os.path.join(ANALOG_DIR, "usb")               # USB videos (not in git)

# Scratch space: raw ONC downloads, lock and state files, Chrome profile (not in git).
WORK_DIR = os.path.join(ROOT, "work")

LOG_DIR = os.path.join(ROOT, "logs")
LOG_FILE = os.path.join(LOG_DIR, "display_log.txt")
MAX_LOG_BYTES = 1_000_000

# --- Fixed settings ------------------------------------------------------------
# Always use the time-zone rules from the tzdata package (kept up to date through
# requirements.txt), not the computer's own copy: BC changed its clock rules in 2026,
# and a Mac that hasn't been updated would otherwise be an hour off.
reset_tzpath(to=[])
LOCAL_TZ = ZoneInfo("America/Vancouver")
SUPPORT_CONTACT = "Ed Mason (edwardmason@oceannetworks.ca)"
TOKEN_PLACEHOLDER = "paste-your-onc-token-here"


# --- .env file -----------------------------------------------------------------
def load_env():
    """Reads KEY=value lines from .env. Blank lines and # comments are ignored."""
    values = {}
    try:
        with open(ENV_FILE, encoding="utf-8-sig") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, value = line.split("=", 1)
                values[key.strip()] = value.strip().strip('"').strip("'").strip()
    except FileNotFoundError:
        pass
    return values


def get_setting(name, default=None):
    """A value from .env, else from the environment, else the default."""
    value = load_env().get(name) or os.environ.get(name)
    return value if value else default


def get_token():
    """The ONC API token, or None if it hasn't been filled in yet."""
    for token in (load_env().get("ONC_TOKEN"), os.environ.get("ONC_TOKEN")):
        if token and token.strip() != TOKEN_PLACEHOLDER:
            return token.strip()
    return None


def set_token(token):
    """Puts the token on the ONC_TOKEN= line of .env (adding the line if needed)."""
    try:
        with open(ENV_FILE, encoding="utf-8-sig") as f:
            lines = f.read().splitlines()
    except FileNotFoundError:
        lines = []
    for i, line in enumerate(lines):
        if line.strip().startswith("ONC_TOKEN="):
            lines[i] = f"ONC_TOKEN={token.strip()}"
            break
    else:
        lines.append(f"ONC_TOKEN={token.strip()}")
    with open(ENV_FILE, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")


def is_test_mode():
    """TEST_MODE=yes in .env makes every update download only 2 clips."""
    return str(get_setting("TEST_MODE", "")).lower() in ("1", "yes", "true", "on")


def get_port():
    try:
        return int(get_setting("DISPLAY_PORT", "8000"))
    except ValueError:
        return 8000


# --- Observatories ---------------------------------------------------------------
# The list lives in live_view/web_display/observatories.json so the web page can read it too.
def load_observatories():
    """Returns (default_id, {id: observatory}) from observatories.json."""
    with open(OBSERVATORIES_FILE, encoding="utf-8") as f:
        data = json.load(f)
    return data["default"], data["observatories"]


def get_observatory(obs_id=None):
    """The observatory with this id (or the default), with its id included. KeyError if unknown."""
    default_id, observatories = load_observatories()
    obs_id = obs_id or default_id
    return {"id": obs_id, **observatories[obs_id]}


def observatory_port(obs_id):
    """Each observatory has its own web server: DISPLAY_PORT for the first one in
    observatories.json, DISPLAY_PORT + 1 for the second, and so on."""
    _, observatories = load_observatories()
    return get_port() + list(observatories).index(obs_id)


def observatory_paths(obs_id):
    """Where one observatory's videos, cached clips, lock and state files live."""
    media = os.path.join(MEDIA_DIR, obs_id)
    return SimpleNamespace(
        media=media,
        playlist=os.path.join(media, "playlist.txt"),
        clips=os.path.join(WORK_DIR, "clips", obs_id),      # raw ONC clips, kept between runs
        lock=os.path.join(WORK_DIR, f"update_{obs_id}.lock"),
        concat_list=os.path.join(WORK_DIR, f"ffmpeg_list_{obs_id}.txt"),
        stitched=os.path.join(WORK_DIR, f"stitched_{obs_id}.mp4"),
        launcher_state=os.path.join(WORK_DIR, f"launcher_{obs_id}.json"),
        browser_profile=os.path.join(WORK_DIR, f"browser_{obs_id}"),
    )


# --- Logging -------------------------------------------------------------------
def redact(text):
    """Removes the ONC token from text (ONC error messages include it in the URL)."""
    text = str(text)
    token = get_token()
    if token:
        text = text.replace(token, "***TOKEN***")
    return text


def log_message(message):
    """Appends a timestamped line to logs/display_log.txt."""
    stamp = datetime.now(LOCAL_TZ).strftime("%Y-%m-%d %I:%M %p")
    entry = f"[{stamp}] {redact(message)}"
    print(entry)
    try:
        os.makedirs(LOG_DIR, exist_ok=True)
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(entry + "\n")
    except OSError as e:
        print(f"Could not write to log file: {e}")


def rotate_log():
    """Keeps the log from growing forever: once it passes 1 MB the old one is set aside."""
    try:
        if os.path.getsize(LOG_FILE) > MAX_LOG_BYTES:
            os.replace(LOG_FILE, os.path.join(LOG_DIR, "display_log_previous.txt"))
    except OSError:
        pass


# --- Processes -----------------------------------------------------------------
def pid_alive(pid):
    """True if a process with this id is still running."""
    if not pid:
        return False
    if not IS_WINDOWS:
        try:
            os.kill(int(pid), 0)        # signal 0: only checks the process exists
        except ProcessLookupError:
            return False
        except PermissionError:
            return True
        try:                            # a finished child that hasn't been collected yet
            done, _ = os.waitpid(int(pid), os.WNOHANG)
            return done == 0
        except ChildProcessError:
            return True
    kernel32 = ctypes.windll.kernel32
    handle = kernel32.OpenProcess(0x1000, False, int(pid))  # PROCESS_QUERY_LIMITED_INFORMATION
    if not handle:
        return False
    try:
        exit_code = ctypes.c_ulong()
        ok = kernel32.GetExitCodeProcess(handle, ctypes.byref(exit_code))
        return bool(ok) and exit_code.value == 259  # STILL_ACTIVE
    finally:
        kernel32.CloseHandle(handle)


def end_process(pid, wait=10):
    """Ends a process (on Windows, everything it started too) and waits up to `wait`
    seconds for it to go."""
    import subprocess
    import time
    if not pid_alive(pid):
        return
    if IS_WINDOWS:
        subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"],
                       capture_output=True, creationflags=NO_WINDOW)
    else:
        try:
            os.kill(int(pid), signal.SIGTERM)
        except OSError:
            return
    for _ in range(wait * 5):
        if not pid_alive(pid):
            return
        time.sleep(0.2)
    if not IS_WINDOWS:
        try:
            os.kill(int(pid), signal.SIGKILL)
        except OSError:
            pass
