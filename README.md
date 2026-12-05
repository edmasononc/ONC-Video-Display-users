# BMSC China Creek Observatory Display

A lobby display for the **Bamfield Marine Sciences Centre (BMSC)** visitor centre. It downloads the previous day's underwater footage from the [Ocean Networks Canada (ONC)](https://www.oceannetworks.ca/) China Creek Observatory, stitches it into one loop, and plays it on the TV.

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

## First-time setup (once per computer)

1. Install **Python 3.10+** from [python.org](https://www.python.org/downloads/) (tested on 3.13) and **Google Chrome**. Microsoft Edge is used if Chrome isn't installed.
2. Put this folder anywhere, e.g. `Documents\BMSCDisplay`.
3. Double-click **`create_desktop_shortcuts.bat`**. This adds **Start BMSC Display** and **Stop BMSC Display** to the desktop.
4. Double-click **Start BMSC Display**. The first run installs what it needs into a `.venv` folder (a few minutes), then asks for your ONC token as described above.

---

## Daily use (staff)

| To… | Do this |
|---|---|
| Start the display | Double-click **Start BMSC Display** on the desktop |
| Go full screen | Click **⛶ Full Screen** (bottom right). It fades away when the mouse is still |
| Leave full screen | Move the mouse and click **✖ Exit Full Screen**, or press **Esc** |
| Close the video window | Close the browser window as usual |
| Stop everything | Double-click **Stop BMSC Display** |
| Something looks wrong | Double-click **Start BMSC Display** again. It won't start a second copy: it re-opens the screen and checks for new footage |

On start, the display immediately plays the last downloaded video. Yesterday's footage downloads in the background and the screen switches to it within a minute of it being ready. A full day is about 24 clips of ~300 MB each (~7.5 GB), so this can take up to an hour depending on the internet connection.

---

## How it works

| File | What it does |
|---|---|
| `start_display.bat` | What the desktop shortcut runs. Sets up `.venv` on first run, then starts `launch.py` with no console window |
| `stop_display.bat` | Stops the browser, web server and any download in progress |
| `launch.py` | Checks the token, starts a web server only this computer can reach (`127.0.0.1:8000`), opens the display in a maximized browser window, starts the updater |
| `update_video.py` | Downloads yesterday's clips, stitches them with FFmpeg, writes the subtitle (timestamp) file and updates the playlist. Skips if yesterday's video is already showing |
| `config.py` | Folder locations, reading `.env`, logging |
| `web_display/` | Everything the browser sees: `index.html`, logo, placeholder video |

The web server only serves the `web_display/` folder, so `.env` and the code can't be read from the browser.

### Folders created while running (not in git)

```
.env                    your settings and token
.venv/                  Python packages (made by start_display.bat)
logs/display_log.txt    what happened and when: check here first
web_display/media/      the current video, subtitles and playlist.txt
work/                   temporary downloads, lock file, browser profile
```

To run an update by hand, or from Task Scheduler for a nightly refresh:

```
.venv\Scripts\python.exe update_video.py           (skips if already up to date)
.venv\Scripts\python.exe update_video.py --force   (downloads again anyway)
.venv\Scripts\python.exe update_video.py --test    (quick test: only 2 clips, ~5 minutes)
```

To make every update a 2-clip test (including ones started from the desktop shortcut), add `TEST_MODE=yes` to `.env`. Remove the line to go back to full days. Test videos are tagged `_TEST`, so the next normal run always replaces them with a full day.

---

## Updating the software

All machine-specific settings and generated files are ignored by git, so updating never conflicts with them:

```
git pull
```

Then double-click **Start BMSC Display**. If `requirements.txt` changed, the packages are reinstalled automatically.

Releases are tagged (`v1.0.0`, `v1.1.0`, …). To put a computer on a specific release: `git checkout v1.1.0`.

---

## Troubleshooting

| Symptom | Check |
|---|---|
| Placeholder video keeps playing | `logs/display_log.txt`. A `401 Unauthorized` line means the token in `.env` is wrong or missing |
| Red text: "Display stopped" | The web server isn't running. Double-click **Start BMSC Display** |
| "Another program is using port 8000" | Restart the computer, or change `DISPLAY_PORT` in `.env` |
| Timestamps wrong | Check the computer's clock and time zone |
| Setup window shows an error | Python missing or no internet during first run. Run `start_display.bat` again |

The map generator in `map/` needs extra packages: `pip install -r requirements-map.txt`.

---

## License

Internal tool — Bamfield Marine Sciences Centre. Not for public distribution.
