# Data

- `weather/nasa_power_suez_sinai_2025.csv` 8 sites, every day of 2025, 3 times a day (daytime only). Roughness, tilt, land cover, reserve and power line distance are assumed, the rest is real.
- `weather/satellite_grid_2025.csv` 665 cells for the map, each month is one average day. It has no dust, wind or humidity so the appendix model cant use it.
- `regions` borders for the map
- `terrain` height and land type around Taba, no weather
- `synthetic` made up data for the tests

## Sources

| What | From |
|---|---|
| Weather at 8 sites | NASA POWER |
| Radiation on the map | EUMETSAT CM SAF SARAH-3, by Open-Meteo.com (CC BY 4.0) |
| Temperature on the map | Copernicus ERA5-Land, by Open-Meteo.com (CC BY 4.0) |
| Height and slope on the map | Copernicus DEM |
| Land cover | ESA WorldCover 2021 (CC BY 4.0) |
| Taba terrain | SRTM |
| Region borders | geoBoundaries, from OpenStreetMap (ODbL 1.0) |

## Using your own file

`scpp simulate --csv FILE --data-origin REAL`

Look at the first line of the NASA file to see the columns it needs.
