"""Starts the BMSC display with no console window.

start_display.bat runs this with pythonw.exe. It:
  1. makes sure your ONC token is in .env (opens Notepad for you if it isn't),
  2. starts a small web server that only this computer can reach,
  3. opens Chrome (or Edge) on the display page (staff press the page's Full Screen button),
  4. runs update_video.py in the background to fetch yesterday's footage.

Clicking the shortcut again while the display is running does not start a second copy:
it re-opens the browser if it was closed and checks for new footage.

    launch.py             start the display
    launch.py --stop      stop the display (stop_display.bat)
    launch.py --headless  server and updater only, no browser or pop-ups (for testing)
"""
import argparse
import ctypes
import functools
import json
import os
import shutil
import socket
import subprocess
import sys
import urllib.request
from http.server import ThreadingHTTPServer

# pythonw.exe has no console: give print() and error output somewhere harmless to go.
if sys.stdout is None:
    sys.stdout = open(os.devnull, "w")
if sys.stderr is None:
    sys.stderr = open(os.devnull, "w")

from RangeHTTPServer import RangeRequestHandler  # noqa: E402

import config  # noqa: E402
from config import log_message  # noqa: E402

STATE_FILE = os.path.join(config.WORK_DIR, "launcher_state.json")
STATUS_PATH = "/bmsc-display-status"
STATUS_BODY = b"bmsc-display"
CREATE_NO_WINDOW = 0x08000000
APP_TITLE = "BMSC Display"


# --- Pop-up messages ----------------------------------------------------------------
def show_message(text, error=False):
    flags = 0x10 if error else 0x40          # error / information icon
    flags |= 0x40000 | 0x10000               # keep on top, bring to front
    ctypes.windll.user32.MessageBoxW(None, text, APP_TITLE, flags)


# --- Web server --------------------------------------------------------------------
class DisplayRequestHandler(RangeRequestHandler):
    """Serves web_display/ with video seeking (Range) support, plus a status check."""

    def do_GET(self):
        if self.path == STATUS_PATH:
            self.send_response(200)
            self.send_header("Content-Type", "text/plain")
            self.send_header("Content-Length", str(len(STATUS_BODY)))
            self.end_headers()
            self.wfile.write(STATUS_BODY)
            return
        super().do_GET()

    def end_headers(self):
        if self.path.split("?")[0].endswith("playlist.txt"):
            self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def log_message(self, format, *args):
        pass  # don't log every video chunk request


class DisplayServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = False

    def server_bind(self):
        # On Windows, refuse to share the port, so a second copy fails cleanly.
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()

    def handle_error(self, request, client_address):
        pass  # the browser dropping a connection mid-video is normal


def make_server(port):
    handler = functools.partial(DisplayRequestHandler, directory=config.WEB_ROOT)
    return DisplayServer(("127.0.0.1", port), handler)


def display_already_running(port):
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}{STATUS_PATH}", timeout=2) as r:
            return r.read() == STATUS_BODY
    except Exception:
        return False


# --- Launcher state (which processes to stop) ----------------------------------------
def read_state():
    try:
        with open(STATE_FILE, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def write_state(**values):
    state = read_state()
    state.update(values)
    os.makedirs(config.WORK_DIR, exist_ok=True)
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(state, f)


def clear_state():
    try:
        os.remove(STATE_FILE)
    except OSError:
        pass


# --- Token --------------------------------------------------------------------------
def ensure_token(interactive):
    """Makes sure .env exists and has a token. Opens it in Notepad if the token is missing."""
    if not os.path.exists(config.ENV_FILE):
        shutil.copyfile(config.ENV_EXAMPLE_FILE, config.ENV_FILE)
        log_message("Created the .env settings file from .env.example.")
    if config.get_token():
        return True
    if not interactive:
        log_message("WARNING: No ONC API token in .env, so no new video will be downloaded.")
        return False

    show_message(
        "The display needs your ONC API token before it can download new footage.\n\n"
        "Notepad will now open the settings file (.env).\n\n"
        "  1. Replace  paste-your-onc-token-here  with your token\n"
        "  2. Save (Ctrl+S) and close Notepad\n\n"
        "The display will start when Notepad is closed."
    )
    subprocess.run(["notepad.exe", config.ENV_FILE])
    if config.get_token():
        log_message("ONC API token saved in .env.")
        return True

    log_message("WARNING: No ONC API token in .env, so no new video will be downloaded.")
    show_message(
        "No token was saved, so the display will keep showing the current video "
        "and won't download new footage.\n\n"
        "To add it later, open the .env file in the BMSCDisplay folder with Notepad.",
        error=True,
    )
    return False


# --- Browser ------------------------------------------------------------------------
def find_browser():
    """Google Chrome if installed, otherwise Microsoft Edge (always on Windows 11)."""
    candidates = []
    for base in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA"):
        if os.environ.get(base):
            candidates.append(os.path.join(os.environ[base], "Google", "Chrome", "Application", "chrome.exe"))
    try:
        import winreg
        for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
            try:
                candidates.append(winreg.QueryValue(
                    hive, r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\chrome.exe"))
            except OSError:
                pass
    except ImportError:
        pass
    for base in ("PROGRAMFILES(X86)", "PROGRAMFILES"):
        if os.environ.get(base):
            candidates.append(os.path.join(os.environ[base], "Microsoft", "Edge", "Application", "msedge.exe"))
    return next((c for c in candidates if c and os.path.exists(c)), None)


def open_browser(port):
    """Opens the display in a maximized browser window and returns the browser's process id.

    Staff use the page's own Full Screen button to go full screen (and Exit Full Screen / Esc to leave).
    """
    url = f"http://127.0.0.1:{port}/"
    browser = find_browser()
    if not browser:
        log_message("WARNING: Chrome/Edge not found; opening the default browser instead.")
        os.startfile(url)
        return None
    profile = os.path.join(config.WORK_DIR, "browser-profile")
    process = subprocess.Popen([
        browser,
        "--start-maximized",
        f"--user-data-dir={profile}",   # separate profile: never mixes with personal browsing
        "--no-first-run",
        "--no-default-browser-check",
        "--autoplay-policy=no-user-gesture-required",
        "--disable-session-crashed-bubble",
        "--noerrdialogs",
        url,
    ])
    log_message(f"Opened the display in {os.path.basename(browser)}.")
    return process.pid


# --- Background updater -----------------------------------------------------------------
def start_updater():
    """Runs update_video.py hidden. Its raw output goes to logs/update_output.txt."""
    console_python = os.path.join(os.path.dirname(sys.executable), "python.exe")
    python = console_python if os.path.exists(console_python) else sys.executable
    os.makedirs(config.LOG_DIR, exist_ok=True)
    with open(os.path.join(config.LOG_DIR, "update_output.txt"), "a", encoding="utf-8") as out:
        subprocess.Popen(
            [python, os.path.join(config.ROOT, "update_video.py")],
            cwd=config.ROOT, stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT,
            creationflags=CREATE_NO_WINDOW,
        )
    log_message("Checking ONC for new footage in the background...")


# --- Start / stop --------------------------------------------------------------------------
def start(headless):
    port = config.get_port()
    has_token = ensure_token(interactive=not headless)

    if display_already_running(port):
        log_message("Start clicked while the display was already running.")
        if not headless and not config.pid_alive(read_state().get("browser_pid")):
            write_state(browser_pid=open_browser(port))
        if has_token:
            start_updater()
        return 0

    try:
        server = make_server(port)
    except OSError as e:
        log_message(f"ERROR: Could not start the web server on port {port}: {e}")
        if not headless:
            show_message(
                f"The display could not start because another program is using port {port}.\n\n"
                "Restart the computer and try again. If it keeps happening, "
                f"email {config.SUPPORT_CONTACT}.",
                error=True,
            )
        return 1

    log_message("--------------------------------------------------")
    log_message(f"DISPLAY STARTED (web server on http://127.0.0.1:{port})")
    write_state(launcher_pid=os.getpid(), port=port, browser_pid=None)
    if not headless:
        write_state(browser_pid=open_browser(port))
    if has_token:
        start_updater()

    try:
        server.serve_forever()
    finally:
        server.server_close()
        clear_state()
    return 0


def stop(quiet):
    port = config.get_port()
    state = read_state()
    if not display_already_running(port):
        clear_state()
        if not quiet:
            show_message("The display is not running.")
        return 0

    # Ending the launcher with /T also ends the browser and any update it started.
    for pid in (state.get("browser_pid"), state.get("launcher_pid")):
        if pid and config.pid_alive(pid):
            subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"],
                           capture_output=True, creationflags=CREATE_NO_WINDOW)
    clear_state()
    log_message("DISPLAY STOPPED (stop_display.bat)")
    if not quiet:
        show_message("The display has been stopped.")
    return 0


def main():
    parser = argparse.ArgumentParser(description="Start or stop the BMSC display.")
    parser.add_argument("--stop", action="store_true", help="stop the running display")
    parser.add_argument("--headless", action="store_true",
                        help="no browser and no pop-ups (for testing)")
    args = parser.parse_args()

    os.chdir(config.ROOT)
    config.rotate_log()
    try:
        return stop(quiet=args.headless) if args.stop else start(args.headless)
    except Exception as e:
        log_message(f"ERROR: The launcher crashed. Details: {e}. "
                    f"Please email {config.SUPPORT_CONTACT} with this message.")
        if not args.headless:
            show_message(f"The display hit a problem:\n\n{config.redact(e)}\n\n"
                         f"Please email {config.SUPPORT_CONTACT}.", error=True)
        return 1


if __name__ == "__main__":
    sys.exit(main())
