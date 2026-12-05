import matplotlib.pyplot as plt
import cartopy.crs as ccrs
import cartopy.feature as cfeature
import xarray as xr
import os

def create_dashboard_map():
    print("Loading geographic data...")

    lat_min, lat_max = 48.75, 49.3
    lon_min, lon_max = -125.25, -124.75

    try:
        ds = xr.open_dataset("map/gebco_vancouver_island.nc")

        # Handle latitude order safely
        lat0, lat1 = (lat_min, lat_max) if ds.lat[0] < ds.lat[-1] else (lat_max, lat_min)

        elevation = ds["elevation"].sel(
            lat=slice(lat0, lat1),
            lon=slice(lon_min, lon_max)
        ).load()
        ds.close()
    except Exception as e:
        print(f"ERROR: Could not find or read the GEBCO file. Details: {e}")
        return

    fig = plt.figure(figsize=(8, 8), dpi=150)
    ax = plt.axes(projection=ccrs.Mercator())

    ax.set_extent([lon_min, lon_max, lat_min, lat_max], crs=ccrs.PlateCarree())

    print("Drawing map features...")

    ax.add_feature(cfeature.LAND.with_scale("10m"), facecolor="#e6e1d8", zorder=1)
    ax.add_feature(cfeature.COASTLINE.with_scale("10m"), edgecolor="black", linewidth=0.5, zorder=3)
    ax.add_feature(cfeature.RIVERS.with_scale("10m"), edgecolor="#aac6e5", zorder=2)

    print("Overlaying bathymetry...")
    ocean_depth = elevation.where(elevation <= 0)

    ax.pcolormesh(
        ocean_depth.lon, ocean_depth.lat, ocean_depth,
        transform=ccrs.PlateCarree(),
        cmap="Blues_r",
        vmin=-300, vmax=0,
        shading="auto",
        zorder=0
    )

    print("Adding BMSC and China Creek markers...")
    locations = {
        "BMSC": {"lat": 48.835634, "lon": -125.135288},
        "China Creek": {"lat": 49.154, "lon": -124.8025}
    }

    for name, coords in locations.items():
        ax.plot(
            coords["lon"], coords["lat"],
            marker="o", color="#ff6b6b", markersize=10,
            markeredgecolor="black", markeredgewidth=1.5,
            transform=ccrs.PlateCarree(), zorder=5
        )
        ax.text(
            coords["lon"] + 0.012, coords["lat"] - 0.004, name,
            transform=ccrs.PlateCarree(),
            fontsize=10, fontweight="bold", color="black",
            bbox=dict(facecolor="white", alpha=0.8, edgecolor="none", pad=2),
            zorder=6
        )

    print("Saving map.png to web_display folder...")
    os.makedirs("web_display", exist_ok=True)
    plt.savefig(
        "web_display/map.png",
        bbox_inches="tight",
        pad_inches=0,
        transparent=False,
        facecolor="#c5def5"
    )
    plt.close()
    print("Map generated successfully!")