# BMSC Observatory Display

A lobby display for the **Bamfield Marine Sciences Centre (BMSC)** visitor centre. When started, it downloads the most recent underwater footage from a nearby [Ocean Networks Canada (ONC)](https://www.oceannetworks.ca/) observatory, stitches it into one loop, and plays it on the TV. Each observatory has its own start shortcut and runs on its own, so two screens can show both at once:

| Desktop shortcut | Observatory | ONC location code | Screen | 24 clips |
|---|---|---|---|---|
| **start_china_creek** | China Creek Observatory, Alberni Inlet (110 m deep) | `CCIP` | 1 (main) | ~10 GB |
| **start_folger_pinnacle** | Folger Pinnacle Observatory, Barkley Sound (25 m deep) | `FGPPN` | 2 | ~0.7 GB |

**What plays:** each observatory keeps one saved video of 24 clips (ONC records about one 5-minute clip per hour). Its file name says when its newest footage was recorded, e.g. `web_display/media/china_creek/video_2026-12-05_1400.mp4`. Every time a start shortcut is clicked:

| The saved video is… | What happens |
|---|---|
| from **today** | It's shown straight away. Nothing is downloaded |
| from **yesterday or earlier** (or there isn't one yet) | A new one is made: the **newest clip** is downloaded and loops on screen straight away (with its timestamps) while the **23 clips before it** download; all 24 are then stitched into the new saved video, which replaces the single clip and loops from then on |
| …and a new one **can't be made** (no internet, ONC has nothing newer, too few clips) | The last saved video is shown |

---

## 🔑 Where your ONC API token goes

**In the `.env` file in this folder, on the `ONC_TOKEN=` line.** Nowhere else.

```
ONC_TOKEN=1a2b3c4d-5e6f-7a8b-9c0d-1e2f3a4b5c6d
```

- You don't have to create the file yourself: the first time you start the display, it copies `.env.example` to `.env`, opens it in Notepad and tells you what to do.
- To change the token later, open `.env` with Notepad, edit the line, save.
- Find your token at [data.oceannetworks.ca](https://data.oceannetworks.ca): **Profile → Web Services API**.
- `.env` is listed in `.gitignore`, so the token is never committed. Only the template `.env.example` is in git.

---

## Setting up a new computer (once)

### 1. Install

| Install | From | Notes |
|---|---|---|
| **Python 3.10 or newer** | [python.org/downloads](https://www.python.org/downloads/) | Tested on 3.13. Use the python.org installer, not the Microsoft Store version: the start files look for the `py` launcher it installs. Ticking "Add python.exe to PATH" doesn't hurt |
| **Git for Windows** | [git-scm.com](https://git-scm.com/download/win) | Includes Git Bash. Used to download this project and update it later |
| **Google Chrome** (optional) | [google.com/chrome](https://www.google.com/chrome/) | Microsoft Edge (built into Windows 11) is used if Chrome isn't installed |

Nothing else needs installing by hand:
- **The Python packages** (`onc`, `imageio-ffmpeg`, `rangehttpserver`, `tzdata`) are installed automatically into a `.venv` folder on the first start. That needs internet access to pypi.org.
- **FFmpeg** comes inside `imageio-ffmpeg`.
- **The mapping packages** (`requirements-map.txt`) are only needed to regenerate the map, which is already in the folder.

### 2. Get the project

In Git Bash (or PowerShell), from the folder it should live in, e.g. `Documents`:

```
git clone https://github.com/edmasononc/ONC-Video-Display-users.git BMSCDisplay
```

If the repository is private, Git asks you to sign in to GitHub. The display computer doesn't need GitHub access after that, unless it will pull updates.

If you copy the folder from another computer instead, leave out `.venv\`, `work\`, `web_display\media\` and `logs\` (`.venv` in particular only works on the computer that made it). If it arrives as a downloaded zip, right-click the zip → **Properties** → **Unblock** before extracting, or Windows may block the `.bat` files.

### 3. First start and the ONC token

1. In File Explorer, double-click **`start_china_creek.bat`** in the BMSCDisplay folder.
2. The first time, a window installs the Python packages (a few minutes). Leave it open.
3. Notepad then opens the new `.env` file. Replace `paste-your-onc-token-here` on the `ONC_TOKEN=` line with **their** ONC token (from their account at [data.oceannetworks.ca](https://data.oceannetworks.ca): **Profile → Web Services API**), save (Ctrl+S) and close Notepad.
4. The display opens and starts making its first video (China Creek's first one is ~9 GB and can take up to an hour).

You can also make `.env` before the first start: copy `.env.example` to `.env` in the same folder and edit the `ONC_TOKEN=` line. The file must be named exactly `.env` (with Windows hiding file extensions, it's easy to end up with `.env.txt`; copying `.env.example` avoids that).

### 4. Desktop shortcuts

Double-click **`create_desktop_shortcuts.bat`**. It adds **start_china_creek**, **start_folger_pinnacle** and **stop_display** to the desktop.

### 5. Check the computer

- **Screens:** with two screens, China Creek opens on screen 1 (the main screen) and Folger Pinnacle on screen 2. If they're the wrong way round, swap the `screen` numbers in `web_display\observatories.json`.
- **Sleep:** set Windows not to put the computer to sleep while the display runs (the screen turning off is fine).
- **Disk space:** keep about 30 GB free. China Creek alone holds ~9 GB of clips plus a ~9 GB saved video.
- **Clock and time zone:** both must be right; "is the saved video from today" uses them.
- **Ports:** the displays use ports 8000 (China Creek) and 8001 (Folger Pinnacle). Only if another program already uses them, set a different `DISPLAY_PORT` in `.env`.

---

## Daily use (staff)

| To… | Do this |
|---|---|
| Show China Creek | Double-click **start_china_creek** on the desktop. Its window opens on screen 1 |
| Show Folger Pinnacle | Double-click **start_folger_pinnacle** on the desktop. Its window opens on screen 2 (or screen 1 if there's only one) |
| Show both | Double-click both. Each runs on its own |
| Go full screen | Click **⛶ Full Screen** (bottom right) on that screen. It fades away when the mouse is still |
| Leave full screen | Move the mouse and click **✖ Exit Full Screen**, or press **Esc** |
| Turn a display off | Close its browser window. That stops that observatory's display completely |
| Get today's footage | Double-click the start shortcut. If the saved video isn't from today it makes a new one, even if the display was already running |

That's all staff need: **start shortcut to turn on, close the window to turn off.** (`stop_display` on the desktop stops everything at once, but is never needed day to day.)

When a new video is being made, the newest clip is usually on screen within a minute or two. Folger Pinnacle's full 24 clips (~0.7 GB) follow a few minutes later; China Creek's clips are much larger (~9 GB for 24) and can take up to an hour, depending on the internet connection. Clips download four at a time and each is saved as soon as it finishes, so closing the window part-way through is fine: the next start only downloads the clips that hadn't finished. Clips are also kept between runs, so making a video again soon after only downloads the clips that are new.

The screen each observatory opens on is the `screen` number in `web_display/observatories.json`.

---

## How it works

| File | What it does |
|---|---|
| `start_china_creek.bat`, `start_folger_pinnacle.bat` | What the desktop shortcuts run. Each calls `start_display.bat` with its observatory |
| `start_display.bat` | Sets up `.venv` on first run, then starts `launch.py` with no console window. With no observatory given it shows China Creek |
| `stop_display.bat` | Stops every display: browsers, web servers and any video being made |
| `launch.py` | For one observatory: checks the token, starts its own web server that only this computer can reach (port `DISPLAY_PORT` for China Creek, `DISPLAY_PORT + 1` for Folger Pinnacle; 8000/8001 by default), opens its page in its own maximized browser window on its screen, runs the updater. Stops the server (and any video being made) when that window is closed |
| `update_video.py` | For one observatory: applies the today/older rule above. When making a video it shows the newest clip, stitches the newest 24 with FFmpeg, writes the subtitle (timestamp) file and updates the playlist |
| `config.py` | Folder locations, reading `.env` and the observatory list, logging |
| `web_display/observatories.json` | **The list of observatories**: display name, map label, ONC location code and position |
| `web_display/` | Everything the browser sees: `index.html`, logo, placeholder video, map |

The web server only serves the `web_display/` folder, so `.env` and the code can't be read from the browser.

### Adding or changing an observatory

Edit `web_display/observatories.json`, copy one of the `start_*.bat` files and change the id in it, add it to `create_desktop_shortcuts.bat`, then regenerate the map (below) so it gets a marker.

### Folders created while running (not in git)

```
.env                          your settings and token
.venv/                        Python packages (made by start_display.bat)
logs/display_log.txt          what happened and when: check here first
web_display/media/<id>/       each observatory's current video, subtitles and playlist.txt
work/clips/<id>/              each observatory's newest downloaded clips, reused next start
work/                         also lock files, launcher state, one browser profile per observatory
```

To run an update by hand:

```
.venv\Scripts\python.exe update_video.py --observatory china_creek             (same rule as a start click)
.venv\Scripts\python.exe update_video.py --observatory folger_pinnacle --force (make a new video even if today's exists)
.venv\Scripts\python.exe update_video.py --observatory folger_pinnacle --test  (quick test: newest 2 clips only)
```

To make every update a 2-clip test (including ones started from the desktop shortcuts), add `TEST_MODE=yes` to `.env`. Remove the line to go back to full days. Test videos are saved as `test_<date>_<time>.mp4` and never count as the day's saved video.

---

## Updating the software

All machine-specific settings and generated files are ignored by git, so updating never conflicts with them:

```
git pull
```

Then double-click a start shortcut. If `requirements.txt` changed, the packages are reinstalled automatically.

Releases are tagged (`v1.0.0`, `v1.1.0`, …). To put a computer on a specific release: `git checkout v1.1.0`.

---

## Troubleshooting

| Symptom | Check |
|---|---|
| Placeholder video keeps playing | `logs/display_log.txt` (lines start with the observatory name). A `401 Unauthorized` line means the token in `.env` is wrong or missing |
| Red text: "Display stopped" | The web server isn't running. Double-click a start shortcut |
| "Another program is using port …" | Double-click **stop_display**, then start again. Otherwise restart the computer, or change `DISPLAY_PORT` in `.env` (each observatory uses that port plus its position in the list) |
| Timestamps wrong | Check the computer's clock and time zone |
| Setup window shows an error | Python missing or no internet during first run. Run the start shortcut again |

### The map

The map in the top-left corner is `web_display/map.png`, and the marker positions are in `web_display/map.json`. The page shows BMSC plus the observatory on screen. Both files are made by `map/generate_map.py` from the GEBCO elevation file in `map/` and the observatory list, and are committed, so the lobby computer doesn't need the mapping packages. To change the map, install the extra packages on your own machine and run the generator from this folder:

```
pip install -r requirements-map.txt
python map/generate_map.py
```

The map covers exactly the area of the GEBCO file. An observatory outside that area is left off (the generator prints a warning). If `map.json` is missing, the page simply hides the map.

---

## License

Internal tool — Bamfield Marine Sciences Centre. Not for public distribution.
