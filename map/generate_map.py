"""Generates the map shown in the top-left of the display.

Writes two files used by live_view/web_display/index.html (and the USB video):
    live_view/web_display/map.png    shaded-relief map of Barkley Sound and Alberni Inlet,
                           with a Vancouver Island locator inset
    live_view/web_display/map.json   where to put the BMSC and observatory markers

The observatories come from live_view/web_display/observatories.json; the page shows BMSC plus
the observatory being displayed. Markers and their labels are drawn by the web page
(so they stay sharp and the BMSC dot can pulse); everything else is in the image.

The map covers exactly the area of the GEBCO file below. An observatory outside that
area is left off the map (with a warning): download a larger GEBCO area to include it.

Run from the BMSCDisplay folder (needs: pip install -r requirements-map.txt):
    python map/generate_map.py

Your previous version of this script is kept as map/generate_map_original.py.
"""
import json
import math
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import matplotlib.patheffects as pe  # noqa: E402
import numpy as np  # noqa: E402
import xarray as xr  # noqa: E402
from matplotlib.colors import LightSource, LinearSegmentedColormap  # noqa: E402
from scipy.ndimage import gaussian_filter, zoom  # noqa: E402

import cartopy.crs as ccrs  # noqa: E402
import cartopy.feature as cfeature  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
GEBCO_FILE = os.path.join(HERE, "gebco_vancouver_island.nc")
OUT_PNG = os.path.join(ROOT, "live_view", "web_display", "map.png")
OUT_JSON = os.path.join(ROOT, "live_view", "web_display", "map.json")
OBSERVATORIES_JSON = os.path.join(ROOT, "live_view", "web_display", "observatories.json")

WIDTH_PX = 720          # image width; the page shows it at about half this size
UPSAMPLE = 6            # smooths the ~450 m GEBCO grid for display

# BMSC is always shown; the observatories are added from observatories.json
BMSC = {"id": "here", "label": "BMSC", "name": "Bamfield Marine Sciences Centre",
        "lat": 48.835634, "lon": -125.135288, "labelSide": "right"}


def load_places():
    with open(OBSERVATORIES_JSON, encoding="utf-8") as f:
        observatories = json.load(f)["observatories"]
    places = [BMSC]
    for obs_id, obs in observatories.items():
        places.append({"id": obs_id, "label": obs["mapLabel"], "name": obs["name"],
                       "lat": obs["lat"], "lon": obs["lon"], "labelSide": obs.get("labelSide", "right")})
    return places

# Colours (match the dashboard: dark cards, #559cbe accent)
FONT = "Segoe UI"
WATER_LABEL = "#a8d4ee"
HIGHLIGHT = "#ffb347"   # same amber as the BMSC marker
OCEAN_CMAP = LinearSegmentedColormap.from_list(
    "ocean", [(0.0, "#5ea6cc"), (0.2, "#2f78a3"), (0.55, "#17507a"), (1.0, "#0a2742")])
LAND_CMAP = LinearSegmentedColormap.from_list(
    "land", [(0.0, "#2c3a30"), (0.25, "#3f4d3d"), (0.55, "#5c614f"), (0.8, "#7e7867"), (1.0, "#a8a190")])
INSET_OCEAN = "#0d2b45"
INSET_LAND = "#5a6852"


def halo(width=3, color="#000000", alpha=0.55):
    return [pe.withStroke(linewidth=width, foreground=color, alpha=alpha)]


def load_elevation():
    ds = xr.open_dataset(GEBCO_FILE)
    elev = ds["elevation"].sortby("lat").sortby("lon")
    lats, lons = elev.lat.values, elev.lon.values
    data = elev.values.astype(float)
    ds.close()
    data = gaussian_filter(data, sigma=0.7)
    data = zoom(data, UPSAMPLE, order=3)
    lats = np.linspace(lats[0], lats[-1], data.shape[0])
    lons = np.linspace(lons[0], lons[-1], data.shape[1])
    return lats, lons, data


def shaded_relief(lats, lons, elev):
    """Colours land by height and water by depth, then adds hill shading."""
    land = elev > 0
    rgb = np.where(land[..., None],
                   LAND_CMAP(np.clip(elev / 1300.0, 0, 1))[..., :3],
                   OCEAN_CMAP(np.clip(-elev / 300.0, 0, 1))[..., :3])
    mid_lat = math.radians(lats.mean())
    dx = (lons[1] - lons[0]) * 111_320 * math.cos(mid_lat)
    dy = (lats[1] - lats[0]) * 111_320
    light = LightSource(azdeg=315, altdeg=40)
    # Stronger relief on land, gentle texture under water
    shade_elev = np.where(land, elev, elev * 0.35)
    return light.shade_rgb(rgb, shade_elev, vert_exag=1.8, dx=dx, dy=dy, blend_mode="soft")


def draw_inset(fig, main_extent, frac):
    """Vancouver Island locator with a box showing the main map's area."""
    ax = fig.add_axes(frac, projection=ccrs.Mercator())
    ax.set_extent([-128.6, -122.7, 48.2, 50.95], crs=ccrs.PlateCarree())
    ax.set_anchor("NW")
    ax.set_facecolor(INSET_OCEAN)
    ax.add_feature(cfeature.LAND.with_scale("10m"), facecolor=INSET_LAND, edgecolor="none")
    ax.add_feature(cfeature.COASTLINE.with_scale("10m"), edgecolor="#cfd8dc", linewidth=0.35)
    for spine in ax.spines.values():
        spine.set_edgecolor("#cfd8dc")
        spine.set_linewidth(1.2)

    lon0, lon1, lat0, lat1 = main_extent
    ax.plot([lon0, lon1, lon1, lon0, lon0], [lat0, lat0, lat1, lat1, lat0],
            color=HIGHLIGHT, linewidth=2.4, transform=ccrs.PlateCarree(), zorder=5)

    text = dict(transform=ccrs.PlateCarree(), fontfamily=FONT, color="white", zorder=6,
                path_effects=halo(2.5))
    ax.text(-126.2, 49.95, "Vancouver\nIsland", fontsize=19, style="italic", ha="center",
            va="center", rotation=-28, linespacing=0.95, **text)
    for name, lat, lon, ha, dlon in (("Vancouver", 49.28, -123.12, "left", 0.14),
                                     ("Victoria", 48.43, -123.37, "left", 0.12)):
        ax.plot(lon, lat, "o", color="white", markersize=5, transform=ccrs.PlateCarree(), zorder=6)
        ax.text(lon + dlon, lat, name, fontsize=17, ha=ha, va="center", **text)


def create_dashboard_map():
    print("Loading GEBCO elevation data...")
    lats, lons, elev = load_elevation()
    lon0, lon1, lat0, lat1 = lons[0], lons[-1], lats[0], lats[-1]

    # Size the image so 1 km is the same length across and down
    mid_lat = math.radians((lat0 + lat1) / 2)
    aspect = (lat1 - lat0) / ((lon1 - lon0) * math.cos(mid_lat))
    height_px = round(WIDTH_PX * aspect)

    print("Shading relief...")
    fig = plt.figure(figsize=(WIDTH_PX / 100, height_px / 100), dpi=100)
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_axis_off()
    ax.imshow(shaded_relief(lats, lons, elev), extent=[lon0, lon1, lat0, lat1],
              origin="lower", aspect="auto", interpolation="bilinear")
    ax.contour(lons, lats, elev, levels=[-200, -100], colors="white", linewidths=0.5, alpha=0.18)
    ax.contour(lons, lats, elev, levels=[0], colors="#e8f1f5", linewidths=1.0, alpha=0.75)
    ax.set_xlim(lon0, lon1)
    ax.set_ylim(lat0, lat1)

    print("Adding labels...")
    water = dict(fontfamily=FONT, color=WATER_LABEL, style="italic", ha="center", va="center",
                 path_effects=halo(3, "#062033", 0.7))
    ax.text(-125.155, 48.905, "Barkley\nSound", fontsize=27, linespacing=0.95, **water)
    ax.text(-124.935, 49.035, "Alberni Inlet", fontsize=24, rotation=62, **water)

    town = dict(fontfamily=FONT, color="white", fontsize=23, va="center", path_effects=halo(3.5))
    ax.plot(-124.8055, 49.2339, "s", color="white", markersize=9, markeredgecolor="#222", zorder=5)
    ax.text(-124.818, 49.2339, "Port Alberni", ha="right", **town)

    # Scale bar (10 km) and north arrow, bottom right
    km_per_deg_lon = 111.32 * math.cos(mid_lat)
    bar_deg = 10 / km_per_deg_lon
    bx1 = lon1 - 0.03
    bx0 = bx1 - bar_deg
    by = lat0 + 0.03
    ax.plot([bx0, bx1], [by, by], color="white", linewidth=5, solid_capstyle="butt",
            path_effects=halo(6), zorder=6)
    for x in (bx0, bx1):
        ax.plot([x, x], [by - 0.004, by + 0.004], color="white", linewidth=2, zorder=6)
    ax.text((bx0 + bx1) / 2, by + 0.012, "10 km", fontfamily=FONT, fontsize=21, color="white",
            ha="center", va="bottom", path_effects=halo(3), zorder=6)
    nx, ny = bx1 - 0.012, by + 0.075
    ax.annotate("", xy=(nx, ny + 0.03), xytext=(nx, ny - 0.012),
                arrowprops=dict(arrowstyle="-|>", color="white", lw=3, mutation_scale=28), zorder=6)
    ax.text(nx, ny + 0.036, "N", fontfamily=FONT, fontsize=22, fontweight="bold", color="white",
            ha="center", va="bottom", path_effects=halo(3), zorder=6)

    print("Drawing Vancouver Island inset...")
    inset_w = 0.56
    inset_h = inset_w * WIDTH_PX / height_px * 0.82
    draw_inset(fig, (lon0, lon1, lat0, lat1), [0.03, 1 - inset_h - 0.018, inset_w, inset_h])

    os.makedirs(os.path.dirname(OUT_PNG), exist_ok=True)
    fig.savefig(OUT_PNG, dpi=100, facecolor=INSET_OCEAN)
    plt.close(fig)

    places = []
    for p in load_places():
        x = (p["lon"] - lon0) / (lon1 - lon0)
        y = (lat1 - p["lat"]) / (lat1 - lat0)
        if not (0 <= x <= 1 and 0 <= y <= 1):
            print(f"WARNING: {p['name']} ({p['lat']}, {p['lon']}) is outside the map area "
                  f"(lat {lat0:.3f} to {lat1:.3f}, lon {lon0:.3f} to {lon1:.3f}), so it is left off. "
                  "Download a larger GEBCO area to include it.")
            continue
        places.append({**p, "x": round(x, 4), "y": round(y, 4)})
    info = {
        "width": WIDTH_PX,
        "height": height_px,
        "places": places,
    }
    with open(OUT_JSON, "w", encoding="utf-8") as f:
        json.dump(info, f, indent=2)

    print(f"Saved {OUT_PNG} ({WIDTH_PX}x{height_px}) and {OUT_JSON}")


if __name__ == "__main__":
    create_dashboard_map()
