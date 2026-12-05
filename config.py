"""Shared settings for the BMSC display: folder layout, the .env file and logging.

Your ONC API token lives in the .env file next to this script, not in the code.
start_display.bat creates .env from .env.example and opens it for you the first time.
"""
import ctypes
import os
from datetime import datetime
from zoneinfo import ZoneInfo

# --- Folder layout -----------------------------------------------------------
ROOT = os.path.dirname(os.path.abspath(__file__))

ENV_FILE = os.path.join(ROOT, ".env")
ENV_EXAMPLE_FILE = os.path.join(ROOT, ".env.example")

# Everything under web_display/ is served to the browser. Nothing secret goes here.
WEB_ROOT = os.path.join(ROOT, "web_display")
MEDIA_DIR = os.path.join(WEB_ROOT, "media")            # generated videos (not in git)
PLAYLIST_FILE = os.path.join(MEDIA_DIR, "playlist.txt")

# Scratch space: raw ONC downloads, lock and state files, Chrome profile (not in git).
WORK_DIR = os.path.join(ROOT, "work")
DOWNLOAD_DIR = os.path.join(WORK_DIR, "downloads")

LOG_DIR = os.path.join(ROOT, "logs")
LOG_FILE = os.path.join(LOG_DIR, "display_log.txt")
MAX_LOG_BYTES = 1_000_000

# --- Fixed settings ------------------------------------------------------------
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


def get_location_code():
    return get_setting("ONC_LOCATION_CODE", "CCIP")


def is_test_mode():
    """TEST_MODE=yes in .env makes every update download only 2 clips."""
    return str(get_setting("TEST_MODE", "")).lower() in ("1", "yes", "true", "on")


def get_port():
    try:
        return int(get_setting("DISPLAY_PORT", "8000"))
    except ValueError:
        return 8000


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
    """True if a Windows process with this id is still running."""
    if not pid:
        return False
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
