# BMSC China Creek Observatory Display

A self-updating kiosk display system for the **Bamfield Marine Sciences Centre (BMSC)** visitor centre. It automatically downloads the previous day's underwater footage from the [Ocean Networks Canada (ONC)](https://www.oceannetworks.ca/) China Creek Observatory, stitches it into a seamless loop, and displays it in a browser-based dashboard on the centre's TV.

---

## How It Works

Each day the system:
1. Connects to the ONC API and retrieves up to 24 five-minute video clips from the China Creek Observatory (Alberni Inlet) for the previous day.
2. Downloads all available clips in parallel and stitches them into a single master `.mp4` using FFmpeg.
3. Generates a WebVTT subtitle file that maps playback time back to real-world local timestamps.
4. Updates `web_display/playlist.txt` with the new filename so the browser picks it up on the next loop — no page refresh needed.

---

## Prerequisites

- **Python 3.10+** (tested on 3.13)
- **Google Chrome**
- An active **ONC API token** — request one at [data.oceannetworks.ca](https://data.oceannetworks.ca)

Install Python dependencies:

```bash
pip install -r requirements.txt
```

---

## Configuration

Open `update_video.py` and replace the placeholder token on the ONC connection line:

```python
onc = ONC("YOUR_TOKEN_HERE", outPath="web_display")
```

The token is the only value that needs to be changed before first use.

---

## File Structure

```
BMSCDisplay/
├── index.html              # Browser dashboard (video player + overlays)
├── update_video.py         # Background downloader / stitcher
├── start_display.bat       # Staff launcher — double-click to run
├── requirements.txt        # Python dependencies
└── web_display/
    ├── ONC_logo.png        # Logo shown on the overlay (add manually)
    ├── playlist.txt        # Tracks the current video filename
    ├── 00_diagnosticLog.txt # Runtime log (auto-created)
    └── *.mp4 / *.vtt       # Generated video and subtitle files
```

> `Documentation/` and `map/` are excluded from version control (see `.gitignore`).

---

## Daily Operation

1. Turn on the TV and computer.
2. Double-click **`start_display.bat`**.
   - Starts a local web server on port 8000.
   - Opens Chrome pointing to `http://localhost:8000`.
   - Silently triggers `update_video.py` in the background.
3. The display immediately loops the video downloaded the previous day.
4. The background script downloads today's footage (~10–15 minutes). On the next loop, the display switches to the new video automatically.

---

## Troubleshooting

| Symptom | Check |
|---|---|
| Black screen on launch | Ensure `web_display/playlist.txt` names a valid `.mp4` file in `web_display/` |
| No new video today | Review `web_display/00_diagnosticLog.txt` for API or download errors |
| Timestamps wrong | Verify the system clock and that the `America/Vancouver` timezone is correct |
| Script exits immediately | Confirm your ONC token is valid and the `onc` package is installed |

Full system documentation is in `Documentation/BMSC_Display_Documentation.txt`.

---

## License

Internal tool — Bamfield Marine Sciences Centre. Not for public distribution.
