# BMSC Observatory Display

Underwater footage from nearby [Ocean Networks Canada (ONC)](https://www.oceannetworks.ca/) observatories for the **Bamfield Marine Sciences Centre (BMSC)** visitor centre. There are two ways to show it:

- **Analog view** (`analog_view/`): makes a video file to copy to a **USB stick** and loop on a TV with no computer attached (like the lobby's Google TV). Currently for **Folger Pinnacle**.
- **Live view** (`live_view/`): a computer plugged into the TV shows the footage in a browser window, with a live clock and map, and fetches new footage itself. **China Creek** and **Folger Pinnacle**, one per screen.

Both work on **Windows** and **Mac**. Every double-click file says which: `…_windows.bat` or `…_mac.command`.

---

## Quick start: Folger Pinnacle on the lobby TV (USB)

The TV has no computer, so the video is made on a Windows PC or a Mac, then carried to the TV on a USB stick.

**Once, on that computer (about 15 minutes):**

1. **Install Python** from [python.org/downloads](https://www.python.org/downloads/) (version 3.10 or newer). On Windows, use the python.org installer, not the Microsoft Store version.
2. **Install Git:** [git-scm.com](https://git-scm.com/download/win) on Windows. On a Mac, the first `git` command offers to install it.
3. **Get the project:** in Git Bash, PowerShell or Mac Terminal, from your Documents folder:
   ```
   git clone https://github.com/edmasononc/ONC-Video-Display-users.git BMSCDisplay
   ```
   If the repository is private, Git asks you to sign in to GitHub.
4. **Get your ONC token:** log in at [data.oceannetworks.ca](https://data.oceannetworks.ca) and copy the token from **Profile → Web Services API**.

**Each time you want new footage on the TV (daily, weekly, whenever):**

1. **Make the video:** in the `BMSCDisplay\analog_view` folder, double-click **`make_usb_folger_pinnacle_windows.bat`** (Windows) or **`make_usb_folger_pinnacle_mac.command`** (Mac).
   - The very first time it installs its Python packages and asks for the ONC token: on Windows Notepad opens, so paste it on the `ONC_TOKEN=` line, save and close; on a Mac a box asks for it.
   - Leave the window open until it says **Done** (roughly 10–30 minutes). The folder then opens with the new file selected, e.g. `Folger_Pinnacle_2026-12-07_1400.mp4`.
2. **Copy it to a USB stick.** The file is about 1.4 GB, so any stick of 2 GB or more works. Delete the old video from the stick if it's still there.
3. **Play it on the TV:** plug the stick in, open the file with the TV's media app or **VLC** (free, from the Google Play store on the TV), turn on **repeat**, and play it full screen.

On a Mac, if you downloaded the project as a zip instead of using `git clone`, right-click each `.command` file → **Open** the first time.

---

## What's in this folder

```
BMSCDisplay/
  README.md                    this file
  .env.example                 template for .env (your ONC token goes in .env)
  requirements.txt             Python packages (installed automatically)
  setup_python_windows.bat     installs/updates the Python packages; the other files call it
  setup_python_mac.sh
  analog_view/                 the USB method
      make_usb_folger_pinnacle_windows.bat / _mac.command
      make_usb_video.py
  live_view/                   the browser displays
      start_china_creek_windows.bat / _mac.command
      start_folger_pinnacle_windows.bat / _mac.command
      stop_display_windows.bat / _mac.command
      create_desktop_shortcuts_windows.bat / _mac.command
      launch.py, update_video.py
      web_display/             the page, logo, map, placeholder, observatory list
  common/                      code both views share: settings, getting clips from ONC
  map/                         map generator (only needed to redraw the map)
```

---

## 🔑 Where your ONC API token goes

**In the `.env` file in the BMSCDisplay folder, on the `ONC_TOKEN=` line.** Both views use it.

```
ONC_TOKEN=1a2b3c4d-5e6f-7a8b-9c0d-1e2f3a4b5c6d
```

- You don't have to create the file yourself: the first time either view runs, it copies `.env.example` to `.env` and asks for the token (Notepad on Windows, a box on a Mac).
- To change the token later, open `.env` with Notepad (or TextEdit on a Mac), edit the line, save. On a Mac, press Cmd+Shift+. in Finder to see hidden files like `.env`.
- Find your token at [data.oceannetworks.ca](https://data.oceannetworks.ca): **Profile → Web Services API**.
- `.env` is listed in `.gitignore`, so the token is never committed. Only the template `.env.example` is in git.

---

## Analog view (USB)

For a TV that only has a USB port. The video file shows the observatory name with a running clock, the ONC logo and the map **as part of the picture**, so it looks like the live view. It doesn't update by itself: make a new file whenever you want newer footage (see the [quick start](#quick-start-folger-pinnacle-on-the-lobby-tv-usb)).

- **What it uses:** the newest 24 clips (ONC records about one 5-minute clip per hour), about 2 hours of video.
- **Where it goes:** `analog_view/usb/`, named after when its newest footage was recorded, e.g. `Folger_Pinnacle_2026-12-07_1400.mp4`. Only the newest file is kept there.
- **The file:** 1920×1080 H.264 MP4 at standard TV colour, about 1.4 GB, so a USB stick formatted either FAT32 or exFAT works.
- **Time:** downloading the clips (~0.7 GB) plus adding the overlay to each, roughly 10–30 minutes depending on the computer. Clips and overlaid clips are kept in `work/`, so a remake soon after is quicker.
- **A quick test:** `.venv\Scripts\python.exe analog_view\make_usb_video.py --observatory folger_pinnacle --test` uses only the newest 2 clips and makes a `…_TEST.mp4`, which never replaces the real file.
- **On a Mac** the text is in Arial (a Mac doesn't have Segoe UI, which Windows uses), and Finder opens with the file selected at the end.

---

## Live view (a computer plugged into the TV)

Each observatory has its own start shortcut and runs on its own, so two screens can show both at once:

| Desktop shortcut | Observatory | ONC location code | Screen | 24 clips |
|---|---|---|---|---|
| **start_china_creek** | China Creek Observatory, Alberni Inlet (110 m deep) | `CCIP` | 1 (main) | ~9 GB |
| **start_folger_pinnacle** | Folger Pinnacle Observatory, Barkley Sound (25 m deep) | `FGPPN` | 2 | ~0.7 GB |

**What plays:** each observatory keeps one saved video of 24 clips. Its file name says when its newest footage was recorded, e.g. `live_view/web_display/media/china_creek/video_2026-12-05_1400.mp4`. Every time a start shortcut is clicked:

| The saved video is… | What happens |
|---|---|
| from **today** | It's shown straight away. Nothing is downloaded |
| from **yesterday or earlier** (or there isn't one yet) | A new one is made: the **newest clip** is downloaded and loops on screen straight away (with its timestamps) while the **23 clips before it** download; all 24 are then stitched into the new saved video, which replaces the single clip and loops from then on |
| …and a new one **can't be made** (no internet, ONC has nothing newer, too few clips) | The last saved video is shown |

### Setting up a live-view computer (once)

**Windows:**

1. **Install** Python 3.10 or newer from [python.org](https://www.python.org/downloads/) (not the Microsoft Store version: the start files look for the `py` launcher it installs), Git for Windows from [git-scm.com](https://git-scm.com/download/win), and optionally Google Chrome (Microsoft Edge is used if Chrome isn't installed).
2. **Get the project:** `git clone https://github.com/edmasononc/ONC-Video-Display-users.git BMSCDisplay` (see the quick start). If you copy the folder from another computer instead, leave out `.venv\`, `work\`, `logs\` and `live_view\web_display\media\` (`.venv` only works on the computer that made it). If it arrives as a downloaded zip, right-click the zip → **Properties** → **Unblock** before extracting, or Windows may block the `.bat` files.
3. **First start:** in `live_view`, double-click **`start_china_creek_windows.bat`**. The first time a window installs the Python packages (a few minutes), then Notepad opens `.env`: replace `paste-your-onc-token-here` with the token, save (Ctrl+S) and close Notepad. The display opens and makes its first video (China Creek's first one is ~9 GB and can take up to an hour).
4. **Desktop shortcuts:** in `live_view`, double-click **`create_desktop_shortcuts_windows.bat`**. It adds **start_china_creek**, **start_folger_pinnacle** and **stop_display** to the desktop.

**Mac** (written for macOS but **not yet tested on a real Mac**, so try it before relying on it):

1. **Install** Python 3.10 or newer from [python.org](https://www.python.org/downloads/) (the macOS installer) and Google Chrome (Microsoft Edge is used if Chrome isn't installed).
2. **Get the project:** in Terminal, `cd ~/Documents` then `git clone https://github.com/edmasononc/ONC-Video-Display-users.git BMSCDisplay`. If the Mac offers to install the "command line developer tools" for `git`, let it, then run the command again. (From a downloaded zip, right-click each `.command` file → **Open** the first time.)
3. **First start:** in `live_view`, double-click **`start_china_creek_mac.command`**. A Terminal window opens and the first time installs the Python packages; a box then asks for the ONC token. When it says the display is starting, the Terminal window can be closed.
4. **Desktop shortcuts:** in `live_view`, double-click **`create_desktop_shortcuts_mac.command`**.

**Then check the computer:**

- **Screens:** with two screens, China Creek opens on screen 1 (the main screen) and Folger Pinnacle on screen 2. If they're the wrong way round, swap the `screen` numbers in `live_view/web_display/observatories.json`.
- **Sleep:** set the computer not to sleep while the display runs (the screen turning off is fine).
- **Disk space:** keep about 30 GB free. China Creek alone holds ~9 GB of clips plus a ~9 GB saved video.
- **Clock and time zone:** both must be right; "is the saved video from today" uses them.
- **Ports:** the displays use ports 8000 (China Creek) and 8001 (Folger Pinnacle). Only if another program already uses them, set a different `DISPLAY_PORT` in `.env`.

### Daily use (staff)

| To… | Do this |
|---|---|
| Show China Creek | Double-click **start_china_creek** on the desktop. Its window opens on screen 1 |
| Show Folger Pinnacle | Double-click **start_folger_pinnacle** on the desktop. Its window opens on screen 2 (or screen 1 if there's only one) |
| Show both | Double-click both. Each runs on its own |
| Go full screen | Click **⛶ Full Screen** (bottom right) on that screen. It fades away when the mouse is still |
| Leave full screen | Move the mouse and click **✖ Exit Full Screen**, or press **Esc** |
| Turn a display off | Close its browser window. That stops that observatory's display completely |
| Get today's footage | Double-click the start shortcut. If the saved video isn't from today it makes a new one, even if the display was already running |

That's all staff need: **start shortcut to turn on, close the window to turn off.** (`stop_display` stops everything at once, but is never needed day to day.)

**On a Mac**, closing Chrome's window doesn't quit Chrome, so the display stops about **3 minutes** after its window is closed (the page stops checking in). To stop it straight away, press **Cmd+Q** in that Chrome window.

When a new video is being made, the newest clip is usually on screen within a minute or two. Folger Pinnacle's full 24 clips follow a few minutes later; China Creek's are much larger and can take up to an hour, depending on the internet connection. Clips download four at a time and each is saved as soon as it finishes, so closing the window part-way through is fine: the next start only downloads the clips that hadn't finished.

---

## How it works

| File | What it does |
|---|---|
| `setup_python_windows.bat`, `setup_python_mac.sh` | Set up `.venv` and its packages on first run, and again whenever `requirements.txt` changes. Every other double-click file calls one of them first |
| `common/config.py` | Folder locations, reading `.env` and the observatory list, logging, Windows/Mac differences |
| `common/onc_clips.py` | Lists an observatory's newest 24 clips at ONC and downloads the missing ones into `work/clips/<id>/` (shared by both views; one at a time per observatory) |
| `analog_view/make_usb_folger_pinnacle_*` | Run `make_usb_video.py` for Folger Pinnacle |
| `analog_view/make_usb_video.py` | Gets the newest 24 clips, draws the map/logo/name overlay (Pillow), burns it and the clock into each clip (FFmpeg) and joins them into `analog_view/usb/<Observatory>_<date>_<time>.mp4` |
| `live_view/start_china_creek_*`, `start_folger_pinnacle_*` | What the desktop shortcuts run. Each calls `start_display_windows.bat` / `start_display_mac.sh` with its observatory |
| `live_view/start_display_*` | Runs the setup, then starts `launch.py` in the background |
| `live_view/stop_display_*` | Stops every display: browsers, web servers and any video being made |
| `live_view/launch.py` | For one observatory: checks the token, starts its own web server that only this computer can reach (port `DISPLAY_PORT`, `DISPLAY_PORT + 1`, …), opens its page in its own maximized browser window on its screen, runs the updater. Stops the server (and any video being made) when that window is closed: it watches the browser itself, and the page checks in every 15 seconds, so a page that's been gone for 3 minutes also counts as closed |
| `live_view/update_video.py` | For one observatory: applies the today/older rule. When making a video it shows the newest clip, stitches the newest 24 with FFmpeg, writes the timestamps file and updates the playlist |
| `live_view/web_display/observatories.json` | **The list of observatories**: display name, map label, ONC location code, position and screen |
| `live_view/web_display/` | Everything the browser sees: `index.html`, logo, placeholder video, map |

The live view's web server only serves `live_view/web_display/`, so `.env` and the code can't be read from the browser.

### Adding or changing an observatory

Edit `live_view/web_display/observatories.json`, copy one of the `live_view/start_*` files (both the `_windows.bat` and `_mac.command`) and change the id in it, add it to both `create_desktop_shortcuts_*` files, then regenerate the map (below) so it gets a marker. For a USB version, copy the `analog_view/make_usb_folger_pinnacle_*` files the same way.

### Folders created while running (not in git)

```
.env                                  your settings and token
.venv/                                Python packages (made by the setup_python files)
logs/display_log.txt                  what happened and when, for both views: check here first
work/clips/<id>/                      each observatory's newest downloaded clips (shared)
work/usb/<id>/                        clips with the overlay already added, for the next USB video
work/                                 also lock files, launcher state, one browser profile per observatory
live_view/web_display/media/<id>/     each observatory's saved video, timestamps and playlist.txt
analog_view/usb/                      the USB video, ready to copy
```

To run the live view's update by hand (from the BMSCDisplay folder; on a Mac use `.venv/bin/python3` and `/`):

```
.venv\Scripts\python.exe live_view\update_video.py --observatory china_creek             (same rule as a start click)
.venv\Scripts\python.exe live_view\update_video.py --observatory folger_pinnacle --force (make a new video even if today's exists)
.venv\Scripts\python.exe live_view\update_video.py --observatory folger_pinnacle --test  (quick test: newest 2 clips only)
```

To make every live-view update a 2-clip test (including ones started from the desktop shortcuts), add `TEST_MODE=yes` to `.env`. Remove the line to go back to full days. Test videos are saved as `test_<date>_<time>.mp4` and never count as the day's saved video.

---

## Updating the software

All machine-specific settings and generated files are ignored by git, so updating never conflicts with them:

```
git pull
```

Then run a start shortcut or the USB maker as usual. If `requirements.txt` changed, the packages are reinstalled automatically.

If desktop shortcuts were made before the files moved into `live_view/` (December 2026), run `create_desktop_shortcuts_windows.bat` / `_mac.command` again so they point at the new place.

---

## Troubleshooting

| Symptom | Check |
|---|---|
| Placeholder video keeps playing | `logs/display_log.txt` (lines start with the observatory name). A `401 Unauthorized` line means the token in `.env` is wrong or missing |
| Red text: "Display stopped" | The web server isn't running. Double-click a start shortcut |
| "Another program is using port …" | Run **stop_display**, then start again. Otherwise restart the computer, or change `DISPLAY_PORT` in `.env` (each observatory uses that port plus its position in the list) |
| Timestamps wrong | Check the computer's clock and time zone |
| Setup window shows an error | Python missing or no internet during first run. Run the file again |
| USB video won't play on the TV | Try VLC from the Google Play store; check the stick isn't full |

### The map

The map in the top-left corner (of both views) is `live_view/web_display/map.png`, and the marker positions are in `live_view/web_display/map.json`. The page shows BMSC plus the observatory on screen. Both files are made by `map/generate_map.py` from the GEBCO elevation file in `map/` and the observatory list, and are committed, so the display computers don't need the mapping packages. To change the map, install the extra packages on your own machine and run the generator from the BMSCDisplay folder:

```
pip install -r requirements-map.txt
python map/generate_map.py
```

The map covers exactly the area of the GEBCO file. An observatory outside that area is left off (the generator prints a warning). If `map.json` is missing, the page simply hides the map.

---

## License

Internal tool — Bamfield Marine Sciences Centre. Not for public distribution.
