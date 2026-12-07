"""Starts one observatory's display with no console window. Works on Windows and macOS.

The start shortcuts run this: start_china_creek_windows.bat /
start_folger_pinnacle_windows.bat on Windows (with pythonw.exe),
start_china_creek_mac.command / start_folger_pinnacle_mac.command on a Mac. For that
observatory it:
  1. makes sure your ONC token is in .env (asks for it if it isn't),
  2. starts its own small web server that only this computer can reach
     (DISPLAY_PORT for the first observatory, DISPLAY_PORT + 1 for the second, ...),
  3. opens its own Chrome (or Edge) window on its screen (the "screen" number in
     observatories.json; staff press the page's Full Screen button),
  4. runs update_video.py in the background, which shows today's saved video if there is
     one, and otherwise makes a new one (newest clip first, then the newest 24 stitched),
     falling back to the last saved video if it can't.

Each observatory runs on its own, so China Creek can be on one screen and Folger
Pinnacle on another. Closing an observatory's browser window stops its display (web
server and any video being made): on Windows within seconds; on a Mac, where closing
the window doesn't quit Chrome, once the page has been gone for 3 minutes (or straight
away with Cmd+Q). Clicking a start shortcut while that observatory is running does not
start a second copy: it re-opens the window if needed and applies the same video rule,
so staff only ever need the start shortcut and the window's close button.

    launch.py --observatory folger_pinnacle          start an observatory
    launch.py --stop                                 stop all displays (stop_display)
    launch.py --stop --observatory folger_pinnacle   stop just one
    launch.py --headless ...                         server and updater only, no browser or pop-ups (testing)

Observatories are listed in live_view/web_display/observatories.json.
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
import threading
import time
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer

# pythonw.exe has no console: give print() and error output somewhere harmless to go.
if sys.stdout is None:
    sys.stdout = open(os.devnull, "w")
if sys.stderr is None:
    sys.stderr = open(os.devnull, "w")

from RangeHTTPServer import RangeRequestHandler  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "common"))

import config  # noqa: E402
from config import log_message  # noqa: E402

STATUS_PATH = "/bmsc-display-status"
HEARTBEAT_PATH = "/bmsc-display-heartbeat"   # the page calls this every 15 seconds
HEARTBEAT_TIMEOUT = 180   # seconds without it before the page counts as closed (Chrome
                          # slows hidden pages to about one call a minute)
CREATE_NO_WINDOW = config.NO_WINDOW
APP_TITLE = "BMSC Display"


# --- Pop-up messages ----------------------------------------------------------------
def applescript_text(text):
    """Text as an AppleScript string literal."""
    return '"' + text.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n") + '"'


def show_message(text, error=False):
    if config.IS_WINDOWS:
        flags = 0x10 if error else 0x40          # error / information icon
        flags |= 0x40000 | 0x10000               # keep on top, bring to front
        ctypes.windll.user32.MessageBoxW(None, text, APP_TITLE, flags)
    elif config.IS_MAC:
        subprocess.run(["osascript", "-e", "activate", "-e",
                        f"display dialog {applescript_text(text)} with title {applescript_text(APP_TITLE)} "
                        f"buttons {{\"OK\"}} default button \"OK\" with icon {'caution' if error else 'note'}"],
                       capture_output=True)
    else:
        print(text)


# --- Web server --------------------------------------------------------------------
class DisplayRequestHandler(RangeRequestHandler):
    """Serves web_display/ with video seeking (Range) support, plus a status check that
    says which observatory this server belongs to, and the page's heartbeat."""

    def __init__(self, *args, obs_id, **kwargs):
        self.obs_id = obs_id
        super().__init__(*args, **kwargs)

    def send_text(self, text, status=200):
        body = text.encode()
        self.send_response(status)
        self.send_header("Content-Type", "text/plain")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = self.path.split("?")[0]
        if path == STATUS_PATH:
            seen = self.server.last_heartbeat
            age = round(time.time() - seen) if seen else -1
            self.send_text(f"bmsc-display:{self.obs_id}:{age}")
            return
        if path == HEARTBEAT_PATH:
            self.server.last_heartbeat = time.time()
            self.send_text("ok")
            return
        super().do_GET()

    def end_headers(self):
        path = self.path.split("?")[0]
        if path.endswith("playlist.txt") or path == HEARTBEAT_PATH:
            self.send_header("Cache-Control", "no-store")
        elif path.endswith(("/", ".html", ".json", ".js", ".css", ".png")):
            # Check with the server every time, so an updated page or map is used at once.
            self.send_header("Cache-Control", "no-cache")
        super().end_headers()

    def log_message(self, format, *args):
        pass  # don't log every video chunk request


class DisplayServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = False
    last_heartbeat = None   # when the page last checked in (time.time())

    def server_bind(self):
        # On Windows, refuse to share the port, so a second copy fails cleanly.
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()

    def handle_error(self, request, client_address):
        pass  # the browser dropping a connection mid-video is normal


def make_server(port, obs_id):
    handler = functools.partial(DisplayRequestHandler, obs_id=obs_id, directory=config.WEB_ROOT)
    return DisplayServer(("127.0.0.1", port), handler)


def display_status(port):
    """(observatory id, seconds since its page last checked in, or -1 if it never has)
    for the display serving on this port. The id is "" if it's some other program (or
    an older version of this one), or None if nothing answers."""
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}{STATUS_PATH}", timeout=2) as r:
            body = r.read().decode(errors="replace")
    except urllib.error.HTTPError:
        return "", -1
    except Exception:
        return None, -1
    parts = body.split(":")
    if parts[0] != "bmsc-display" or len(parts) < 2:
        return "", -1
    try:
        age = int(parts[2]) if len(parts) > 2 else -1
    except ValueError:
        age = -1
    return parts[1], age


def running_display(port):
    return display_status(port)[0]


# --- Launcher state (which processes to stop), one file per observatory ----------------
def read_state(obs_id):
    try:
        with open(config.observatory_paths(obs_id).launcher_state, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def write_state(obs_id, **values):
    state = read_state(obs_id)
    state.update(values)
    os.makedirs(config.WORK_DIR, exist_ok=True)
    with open(config.observatory_paths(obs_id).launcher_state, "w", encoding="utf-8") as f:
        json.dump(state, f)


def clear_state(obs_id):
    try:
        os.remove(config.observatory_paths(obs_id).launcher_state)
    except OSError:
        pass


# --- Token --------------------------------------------------------------------------
def ask_for_token_mac():
    """Mac: asks for the token in a dialog box and saves it in .env."""
    prompt = ("The display needs your ONC API token before it can download new footage.\n\n"
              "Find it at data.oceannetworks.ca: Profile, then Web Services API.\n\n"
              "Paste it here:")
    result = subprocess.run(
        ["osascript", "-e", "activate", "-e",
         f"display dialog {applescript_text(prompt)} default answer \"\" "
         f"with title {applescript_text(APP_TITLE)} buttons {{\"Cancel\", \"Save\"}} default button \"Save\"",
         "-e", "text returned of result"],
        capture_output=True, text=True,
    )
    token = result.stdout.strip() if result.returncode == 0 else ""
    if token:
        config.set_token(token)


def ensure_token(interactive):
    """Makes sure .env exists and has a token, asking for it if it's missing (Notepad on
    Windows, a dialog box on a Mac)."""
    if not os.path.exists(config.ENV_FILE):
        shutil.copyfile(config.ENV_EXAMPLE_FILE, config.ENV_FILE)
        log_message("Created the .env settings file from .env.example.")
    if config.get_token():
        return True
    if not interactive:
        log_message("WARNING: No ONC API token in .env, so no new video will be downloaded.")
        return False

    if config.IS_WINDOWS:
        show_message(
            "The display needs your ONC API token before it can download new footage.\n\n"
            "Notepad will now open the settings file (.env).\n\n"
            "  1. Replace  paste-your-onc-token-here  with your token\n"
            "  2. Save (Ctrl+S) and close Notepad\n\n"
            "The display will start when Notepad is closed."
        )
        subprocess.run(["notepad.exe", config.ENV_FILE])
    elif config.IS_MAC:
        ask_for_token_mac()
    if config.get_token():
        log_message("ONC API token saved in .env.")
        return True

    log_message("WARNING: No ONC API token in .env, so no new video will be downloaded.")
    show_message(
        "No token was saved, so the display will keep showing the current video "
        "and won't download new footage.\n\n"
        "To add it, start the display again, or put it on the ONC_TOKEN= line of the "
        ".env file in the BMSCDisplay folder.",
        error=True,
    )
    return False


# --- Screens ------------------------------------------------------------------------
def screen_origins():
    """Top-left corner of each screen: the main screen first, then the others from left
    to right."""
    try:
        if config.IS_WINDOWS:
            screens = _windows_screens()
        elif config.IS_MAC:
            screens = _mac_screens()
        else:
            screens = []
    except Exception:
        screens = []
    screens.sort()
    return [(left, top) for _, left, top in screens] or [(0, 0)]


def _windows_screens():
    import ctypes.wintypes as wt
    user32 = ctypes.windll.user32

    class MONITORINFO(ctypes.Structure):
        _fields_ = [("cbSize", wt.DWORD), ("rcMonitor", wt.RECT),
                    ("rcWork", wt.RECT), ("dwFlags", wt.DWORD)]

    screens = []
    callback_type = ctypes.WINFUNCTYPE(ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p,
                                       ctypes.POINTER(wt.RECT), ctypes.c_ssize_t)

    def callback(monitor, dc, rect, data):
        info = MONITORINFO()
        info.cbSize = ctypes.sizeof(MONITORINFO)
        if user32.GetMonitorInfoW(ctypes.c_void_p(monitor), ctypes.byref(info)):
            primary = bool(info.dwFlags & 1)
            screens.append((not primary, info.rcWork.left, info.rcWork.top))
        return 1

    user32.EnumDisplayMonitors(None, None, callback_type(callback), 0)
    return screens


def _mac_screens():
    """Screen positions from macOS's CoreGraphics (in the same points Chrome uses)."""
    cg = ctypes.CDLL("/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics")

    class CGPoint(ctypes.Structure):
        _fields_ = [("x", ctypes.c_double), ("y", ctypes.c_double)]

    class CGSize(ctypes.Structure):
        _fields_ = [("width", ctypes.c_double), ("height", ctypes.c_double)]

    class CGRect(ctypes.Structure):
        _fields_ = [("origin", CGPoint), ("size", CGSize)]

    cg.CGGetActiveDisplayList.argtypes = [ctypes.c_uint32, ctypes.POINTER(ctypes.c_uint32),
                                          ctypes.POINTER(ctypes.c_uint32)]
    cg.CGDisplayBounds.argtypes = [ctypes.c_uint32]
    cg.CGDisplayBounds.restype = CGRect
    cg.CGMainDisplayID.restype = ctypes.c_uint32
    ids = (ctypes.c_uint32 * 16)()
    count = ctypes.c_uint32()
    cg.CGGetActiveDisplayList(16, ids, ctypes.byref(count))
    main = cg.CGMainDisplayID()
    screens = []
    for display in ids[:count.value]:
        bounds = cg.CGDisplayBounds(display)
        screens.append((display != main, int(bounds.origin.x), int(bounds.origin.y)))
    return screens


def screen_position(number):
    """Where to put a window so it opens on screen `number` (1 = main screen). Falls back
    to the main screen if there aren't that many."""
    screens = screen_origins()
    index = number - 1 if 1 <= number <= len(screens) else 0
    left, top = screens[index]
    return left + 60, top + 60


# --- Browser ------------------------------------------------------------------------
def find_browser():
    """Google Chrome if installed, otherwise Microsoft Edge."""
    candidates = []
    if config.IS_MAC:
        for apps in ("/Applications", os.path.expanduser("~/Applications")):
            candidates.append(os.path.join(apps, "Google Chrome.app", "Contents", "MacOS", "Google Chrome"))
        for apps in ("/Applications", os.path.expanduser("~/Applications")):
            candidates.append(os.path.join(apps, "Microsoft Edge.app", "Contents", "MacOS", "Microsoft Edge"))
        return next((c for c in candidates if os.path.exists(c)), None)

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


def open_browser(port, obs):
    """Opens the observatory's page in a maximized window on its screen and returns the
    browser's process id.

    Each observatory has its own browser profile, so its window is a separate program
    that can be closed or stopped without touching the other one. Staff use the page's
    own Full Screen button to go full screen (and Exit Full Screen / Esc to leave).
    """
    url = f"http://127.0.0.1:{port}/?obs={obs['id']}"
    browser = find_browser()
    if not browser:
        log_message("WARNING: Chrome/Edge not found; opening the default browser instead.")
        if config.IS_WINDOWS:
            os.startfile(url)
        else:
            subprocess.run(["open", url])
        return None
    wanted = int(obs.get("screen", 1))
    connected = len(screen_origins())
    x, y = screen_position(wanted)
    process = subprocess.Popen([
        browser,
        f"--user-data-dir={config.observatory_paths(obs['id']).browser_profile}",
        f"--window-position={x},{y}",
        "--start-maximized",
        "--new-window",
        "--disable-background-mode",    # Windows: closing the window really ends the browser
        "--no-first-run",
        "--no-default-browser-check",
        "--autoplay-policy=no-user-gesture-required",
        "--disable-session-crashed-bubble",
        "--noerrdialogs",
        url,
    ], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if 1 <= wanted <= connected:
        where = f"on screen {wanted}"
    else:
        where = (f"on the main screen (it's set to screen {wanted}, but only "
                 f"{connected} screen{'s are' if connected != 1 else ' is'} connected)")
    log_message(f"[{obs['mapLabel']}] Opened in {os.path.basename(browser)} {where}.")
    return process.pid


def stop_update(obs_id):
    """Ends a video being made for this observatory, if any. (Finished clips stay saved,
    so the next start carries on from where it got to.)"""
    try:
        with open(config.observatory_paths(obs_id).lock) as f:
            config.end_process(int(f.read().strip() or 0))
    except (OSError, ValueError):
        pass


def watch_browser(obs, server):
    """Shuts this observatory's display down once its browser window has been closed:
    either the browser itself has ended (Windows, or Cmd+Q on a Mac), or the page has
    stopped checking in (a Mac window closed while Chrome keeps running)."""
    obs_id, label = obs["id"], obs["mapLabel"]
    last_tick = time.time()
    while True:
        time.sleep(2)
        now = time.time()
        if now - last_tick > 60 and server.last_heartbeat:
            # The computer was asleep: give the page a chance to check in again.
            server.last_heartbeat = now
        last_tick = now

        pid = read_state(obs_id).get("browser_pid")
        browser_gone = bool(pid) and not config.pid_alive(pid)
        page_gone = bool(server.last_heartbeat) and now - server.last_heartbeat > HEARTBEAT_TIMEOUT
        if not (browser_gone or page_gone):
            continue
        if browser_gone:
            # A start click may be re-opening the window right now: give it a moment.
            time.sleep(5)
            if config.pid_alive(read_state(obs_id).get("browser_pid")):
                continue
            log_message(f"[{label}] Browser window closed: stopping this display.")
        else:
            log_message(f"[{label}] The display page hasn't been open for "
                        f"{HEARTBEAT_TIMEOUT} seconds: stopping this display.")
            config.end_process(pid)
        stop_update(obs_id)
        server.shutdown()
        return


# --- Background updater -----------------------------------------------------------------
def start_updater(obs):
    """Runs update_video.py hidden for one observatory. Raw output goes to logs/update_output.txt."""
    python = sys.executable
    if config.IS_WINDOWS:   # pythonw.exe runs the launcher; the updater uses python.exe
        console_python = os.path.join(os.path.dirname(sys.executable), "python.exe")
        python = console_python if os.path.exists(console_python) else sys.executable
    os.makedirs(config.LOG_DIR, exist_ok=True)
    with open(os.path.join(config.LOG_DIR, "update_output.txt"), "a", encoding="utf-8") as out:
        subprocess.Popen(
            [python, os.path.join(HERE, "update_video.py"), "--observatory", obs["id"]],
            cwd=config.ROOT, stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT,
            creationflags=CREATE_NO_WINDOW, start_new_session=not config.IS_WINDOWS,
        )
    log_message(f"[{obs['mapLabel']}] Checking the saved video in the background...")


# --- Start / stop --------------------------------------------------------------------------
def start(obs, headless):
    obs_id, label = obs["id"], obs["mapLabel"]
    port = config.observatory_port(obs_id)
    has_token = ensure_token(interactive=not headless)

    running, heartbeat_age = display_status(port)
    if running == obs_id:
        # Already running: bring its window back if it was closed, and apply the same
        # rule as a fresh start (a new video only if the saved one isn't from today).
        log_message(f"[{label}] Start clicked while its display was already running.")
        if not headless:
            state = read_state(obs_id)
            browser_pid = state.get("browser_pid")
            window_age = time.time() - state.get("browser_opened", 0)
            # The page checks in every 15 s; give a just-opened window time to load.
            page_quiet = heartbeat_age > 45 or (heartbeat_age < 0 and window_age > 45)
            if config.pid_alive(browser_pid) and page_quiet:
                # Mac: the window was closed but Chrome is still running. Start it afresh.
                config.end_process(browser_pid)
            if not config.pid_alive(browser_pid):
                write_state(obs_id, browser_pid=open_browser(port, obs), browser_opened=time.time())
        if has_token:
            start_updater(obs)
        return 0

    try:
        server = make_server(port, obs_id)
    except OSError as e:
        log_message(f"[{label}] ERROR: Could not start the web server on port {port}: {e}")
        if not headless:
            show_message(
                f"The {obs['name']} display could not start because another program is "
                f"using port {port}.\n\n"
                "Click stop_display on the desktop, wait a few seconds and try again. If it "
                f"keeps happening, restart the computer or email {config.SUPPORT_CONTACT}.",
                error=True,
            )
        return 1

    log_message("--------------------------------------------------")
    log_message(f"[{label}] DISPLAY STARTED: {obs['name']} (web server on http://127.0.0.1:{port})")
    write_state(obs_id, launcher_pid=os.getpid(), port=port, browser_pid=None)
    if not headless:
        write_state(obs_id, browser_pid=open_browser(port, obs), browser_opened=time.time())
        threading.Thread(target=watch_browser, args=(obs, server), daemon=True).start()
    if has_token:
        start_updater(obs)

    try:
        server.serve_forever()
    finally:
        server.server_close()
        clear_state(obs_id)
        log_message(f"[{label}] DISPLAY STOPPED")
    return 0


def stop(observatories, quiet, include_old=False):
    """Stops the given observatories' displays: browser window, web server and any
    download in progress. With include_old, also a display left running by an older
    version of this program (stop_display does this)."""
    stopped = []
    for obs in observatories:
        obs_id = obs["id"]
        state = read_state(obs_id)
        if running_display(config.observatory_port(obs_id)) == obs_id:
            for pid in (state.get("browser_pid"), state.get("launcher_pid")):
                config.end_process(pid)
            stop_update(obs_id)
            log_message(f"[{obs['mapLabel']}] DISPLAY STOPPED")
            stopped.append(obs["name"])
        clear_state(obs_id)

    # Older versions used one display for everything: stop that too if it's still running.
    old_state = os.path.join(config.WORK_DIR, "launcher_state.json")
    if include_old and os.path.exists(old_state):
        try:
            with open(old_state, encoding="utf-8") as f:
                old = json.load(f)
            if running_display(old.get("port", 0)) == "":
                for pid in (old.get("browser_pid"), old.get("launcher_pid")):
                    config.end_process(pid)
                stopped.append("the display from the previous version")
            os.remove(old_state)
        except (OSError, ValueError):
            pass

    if not quiet:
        show_message("Stopped:\n\n" + "\n".join(stopped) if stopped else "No display was running.")
    return 0


def main():
    parser = argparse.ArgumentParser(description="Start or stop a BMSC observatory display.")
    parser.add_argument("--observatory",
                        help="id from live_view/web_display/observatories.json (default: the default one; "
                             "with --stop: stop only this one)")
    parser.add_argument("--stop", action="store_true", help="stop displays")
    parser.add_argument("--headless", action="store_true",
                        help="no browser and no pop-ups (for testing)")
    args = parser.parse_args()

    os.chdir(config.ROOT)
    config.rotate_log()
    try:
        try:
            if args.stop and not args.observatory:
                _, all_obs = config.load_observatories()
                return stop([config.get_observatory(i) for i in all_obs], quiet=args.headless,
                            include_old=True)
            obs = config.get_observatory(args.observatory)
        except KeyError:
            log_message(f"ERROR: Unknown observatory '{args.observatory}'.")
            if not args.headless:
                show_message(f"Unknown observatory '{args.observatory}'.\n\n"
                             "Check live_view/web_display/observatories.json.", error=True)
            return 1
        if args.stop:
            return stop([obs], quiet=args.headless)
        return start(obs, args.headless)
    except Exception as e:
        log_message(f"ERROR: The launcher crashed. Details: {e}. "
                    f"Please email {config.SUPPORT_CONTACT} with this message.")
        if not args.headless:
            show_message(f"The display hit a problem:\n\n{config.redact(e)}\n\n"
                         f"Please email {config.SUPPORT_CONTACT}.", error=True)
        return 1


if __name__ == "__main__":
    sys.exit(main())
