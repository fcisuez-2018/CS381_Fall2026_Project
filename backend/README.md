# Solar Chimney Simulator, backend

Semester project for CS381. A solar chimney is a big glass roof with a tall tower in the middle. The sun heats the air under the roof, the hot air goes up the tower and spins a turbine.

This part estimates how much power a plant like that would make in Suez, Ismailia, Port Said and Sinai. It reads the weather files, runs the equations, ranks the sites and serves the results to the website. The website is in its own folder, `t4_frontend`.

Jump to: [install](#how-to-run-it), [hosting](#hosting-your-own), [settings](#settings), [API](#api), [database](#database)

## What you need

Python 3.11 or newer. The packages are numpy, pandas and Flask (pytest and ruff for testing), they get installed below.

## How to run it

```bash
python -m venv .venv
source .venv/bin/activate        # on Windows: .venv\Scripts\activate
pip install -e ".[dev]"
scpp simulate                               # NASA data
scpp simulate --dataset satellite_grid_2025 # fills the map
scpp serve --demo-sensors
```

The two simulate commands are only needed the first time, the results are saved in `var/`. The API uses port 5000 and the sensors use 8765.

Other commands:

- `scpp sensor --station turbine_hub` starts one sensor
- `scpp benchmark` compares one process with many
- `scpp fetch-grid` downloads the satellite grid again, needs `pip install -e ".[grid]"`

Tests: `pytest` and `ruff check .`

## Hosting your own

By default only your own computer can open the API. To let other people use it:

```bash
export SCPP_API_HOST=0.0.0.0                              # accept other computers
export SCPP_CORS_ORIGINS=http://localhost:3000,https://my-gui.com   # addresses of your GUI
export SCPP_COMMAND_TOKEN=pick-something-long             # protects the brake command
scpp serve --demo-sensors
```

On Windows PowerShell write `$env:SCPP_API_HOST="0.0.0.0"` and so on.

Then check that it works: `curl http://localhost:5000/api/health`

Things to know:

- Install with `pip install -e .` and keep the `data` folder next to `src`, or set `SCPP_DATA_DIR`.
- Real sensors on other machines also need `SCPP_TELEMETRY_HOST=0.0.0.0`. The sensor port has no password, so only open it on a network you trust.
- There is no login. Anyone who can open the API can read everything and start runs, the token is only for the brake.
- It runs on the Flask development server. For a public site put nginx (or something similar) with https in front of it.
- Start only one backend for each database file, and let `scpp simulate` finish before you start the server. On start it marks unfinished runs as failed.

## Settings

Settings are environment variables, all of them are optional:

| Name | Default |
|---|---|
| `SCPP_API_HOST`, `SCPP_API_PORT` | 127.0.0.1, 5000 |
| `SCPP_TELEMETRY_HOST`, `SCPP_TELEMETRY_PORT` | 127.0.0.1, 8765 |
| `SCPP_DATA_DIR` | `data` |
| `SCPP_DATABASE_PATH` | `var/scpp.sqlite3` |
| `SCPP_WORKER_PROCESSES` | number of cores |
| `SCPP_QUEUE_MAXSIZE` | 20 |
| `SCPP_MAX_SENSORS` | 32 |
| `SCPP_CORS_ORIGINS` | http://localhost:5173 |
| `SCPP_COMMAND_TOKEN` | empty, set it to protect the brake command |
| `SCPP_LOG_LEVEL` | INFO |

## API

Address: `http://127.0.0.1:5000`. Everything is JSON and `POST` needs the header `Content-Type: application/json`.

- Power is average kW. `null` means no value, it is not zero.
- Times are UTC.
- `data_origin` says if the numbers are `REAL`, `REAL_WITH_ASSUMPTIONS` or `SYNTHETIC`. Please show it in your GUI.

### Quick start

```bash
# start a run, you get a run_id back
curl -X POST http://127.0.0.1:5000/api/runs -H "Content-Type: application/json" -d '{"dataset_id": "satellite_grid_2025"}'

# ask again until status is completed
curl http://127.0.0.1:5000/api/runs/RUN_ID

# get the map
curl "http://127.0.0.1:5000/api/map/cells?run_id=RUN_ID&region=suez&metric=power_kw"
```

In all the endpoints with `run_id` or `source` you can also send a dataset id, like `satellite_grid_2025`, and you get its newest finished run. This doesnt work for the `/api/runs/...` ones, they need the real id.

### All endpoints

| Endpoint | What it does |
|---|---|
| `GET /api/health` | is everything running |
| `GET /api/datasets` | datasets you can run |
| `GET /api/models` | models, their inputs and allowed ranges |
| `GET /api/materials` | wall materials and roof types |
| `GET /api/regions` | study areas |
| `GET /api/layers` | reserves and power lines |
| `GET /api/terrain/taba` | terrain cells around Taba |
| `POST /api/runs` | start a run |
| `GET /api/runs` | all runs, newest first |
| `GET /api/runs/{id}` | progress and summary of a run |
| `GET /api/runs/{id}/sites` | every site, and why it was excluded |
| `GET /api/runs/{id}/rankings` | suitable sites, best first |
| `GET /api/runs/{id}/daily` | average per day |
| `GET /api/runs/{id}/monthly` | average per site and month |
| `GET /api/runs/{id}/seasonal` | average per site and season |
| `GET /api/map/regions` | borders of the 4 regions (GeoJSON) |
| `GET /api/map/cells` | one value for each cell |
| `GET /api/map/midday` | sunniest hour of a month in one cell |
| `GET /api/data/{source}` | table with sorting and filters |
| `GET /api/data/{source}/export` | same table as csv |
| `GET /api/charts/series` | data for charts |
| `POST /api/models/solve` | one quick result, nothing is saved |
| `POST /api/parametric` | changes one input and keeps the rest |
| `GET /api/telemetry/latest` | last sensor readings |
| `GET /api/telemetry/stream` | live readings (SSE) |
| `POST /api/commands` | turbine brake |
| `GET /api/commands` | old commands |
| `POST /api/configurations` | save run settings with a name |
| `GET /api/configurations` | saved settings |
| `GET /api/audit` | log of what happened |

Lists take `limit`, from 1 to 1000.

### Runs

`POST /api/runs`, all fields are optional:

| Field | Default |
|---|---|
| `dataset_id` | `nasa_power_2025` |
| `model_id` | `manzanares` |
| `parameter_set` | the first one of the model |
| `geometry` | `collector_diameter_m`, `chimney_height_m`, `chimney_diameter_m` |
| `grid_distance_source` | from the dataset, `dataset` or `computed` |
| `processes` | all cores |
| `chunk_size` | from the dataset |

It answers `202` with the `run_id`. Only one run can work at a time, a second one gets `409`.

`GET /api/runs/{id}` has `status` (`running`, `completed` or `failed`), `progress` from 0 to 1, `error_summary` and `kpis`:

```json
{"status": "completed", "progress": 1.0, "data_origin": "REAL_WITH_ASSUMPTIONS",
 "kpis": {"observations": 8760, "sites": 8, "eligible_sites": 6, "mean_power_kw": 33.61, "peak_power_kw": 55.38, "rows_without_result": 0}}
```

`mean_power_kw` here only counts the suitable sites.

### Map, table and charts

These three share the same parameters:

- `region`: `all`, `suez`, `ismailia`, `port_said` or `sinai`
- `period`: `annual` or a month from `1` to `12`

**Map**, `/api/map/cells?run_id=...&metric=...`

`metric` is `power_kw`, `irradiance`, `air_temp_c`, `delta_t_k` or `slope_deg`.

```json
{"unit": "kW", "cell_size_deg": 0.1, "breaks": {"all": [13.16, 13.38], "region": [13.57]},
 "cells": [{"cell_id": "cell-29.10-32.20", "latitude": 29.1, "longitude": 32.2, "value": 14.185,
            "status": "excluded", "failed_rules": ["grid_distance_above_limit"]}]}
```

`breaks` are the 7 limits between 8 colors (shortened here). Show the `attribution` text on your map, the data licences ask for it.

`/api/map/midday` needs `run_id`, `cell` and `month`.

**Table**, `/api/data/{source}`

- `sort=power_kw`, or `sort=-power_kw` for high to low
- `page` and `page_size` (max 1000)
- `filter` is a JSON list: `[{"column": "slope_deg", "min": 0, "max": 5}, {"column": "status", "values": ["eligible"]}, {"search": "nekhel"}]`

The answer has `total`, `columns` (with label and unit) and `rows`.

**Charts**, `/api/charts/series?source=...&kind=...&variables=...`

| `kind` | You send | You get |
|---|---|---|
| `time` | `variables`, `cell` if you want one site | points over the year or the month |
| `pairs` | `variables=x,y` | points and a fitted line |
| `values` | one variable | list of values for a histogram |
| `groups` | `group_by=power_class`, `status` or `reason` | counts |

Variables: `power_kw`, `irradiance`, `air_temp_c`, `delta_t_k`, `air_speed_ms`. With `pairs` and `values` you can use `slope_deg`, `elevation_m` and `grid_distance_km` too.

For the live sensors use `source=sensors&minutes=5`.

### Quick calculation

`POST /api/models/solve`

```json
{"model_id": "manzanares", "weather": {"G_irrad": 1000, "T_air_c": 20}, "geometry": {"collector_diameter_m": 300}}
```

The power is in `result.net_scpp_output_kw`. The model `manzanares_chimney_v1` also takes `chimney_material` and `roof_cover`. Check `GET /api/models` to see which inputs a model ignores.

`POST /api/parametric`

```json
{"varied_parameter": "chimney_height_m", "values": [100, 200, 300], "irradiance": 800}
```

### Live sensors and brake

```js
const stream = new EventSource("http://127.0.0.1:5000/api/telemetry/stream")
stream.addEventListener("reading", (event) => console.log(JSON.parse(event.data)))
```

The stream only sends new readings, so load `/api/telemetry/latest` first.

`POST /api/commands`

```json
{"command": "brake", "target": "ALL", "reason": "Sandstorm"}
```

`command` is `brake` or `release_brake`, `target` is `ALL`, a site id or a sensor id. If the server has a token send it in the `X-Command-Token` header.

`200` means a sensor confirmed it, `202` means it was sent but nobody answered yet, `503` means there is no turbine sensor connected.

### Connecting your own sensor

Open a TCP connection to port 8765 and send one JSON object per line:

```json
{"type": "telemetry", "sensor_id": "s1", "site_id": "site-suez-001", "station": "turbine_hub", "sequence": 1, "timestamp": "2026-01-01T10:00:00Z", "turbine_rpm": 200.5, "simulated": false}
```

`station` is `collector_perimeter`, `chimney_base` or `turbine_hub`. Add 1 to `sequence` every time. You can also send `temperature_c`, `pressure_drop_pa`, `wind_speed_ms`, `relative_humidity_pct`, `irradiance_w_m2`, `air_speed_ms`, `power_kw` and `brake_engaged`.

When the server sends `{"type": "command", "command_id": "...", "command": "brake"}`, apply it and answer with `{"type": "command_ack", "command_id": "..."}`.

### Errors

```json
{"error": {"code": "conflict", "message": "Run ... is still in progress", "details": null}}
```

| Status | Meaning |
|---|---|
| 400 | wrong input, `message` says what |
| 401 | command token is missing or wrong |
| 404 | not found |
| 405 | wrong method |
| 409 | a run is already in progress |
| 415 | the body is not JSON |
| 500 | something broke, look at the server log |
| 503 | no sensor connected, or too many open streams |

## Database

It is SQLite, so there is no database server to install. The file is created by itself in `var/scpp.sqlite3` the first time you run `scpp simulate` or `scpp serve`. You can put it somewhere else with `SCPP_DATABASE_PATH`.

A new database has no results. Fill it with:

```bash
scpp simulate                               # small, about 3 MB
scpp simulate --dataset satellite_grid_2025 # about 70 MB
```

| Table | What is in it |
|---|---|
| `simulation_runs` | one row per run: status, model, settings, progress |
| `site_results` | every calculated row: site, time, weather, power, suitable or not |
| `site_periods` | averages per site, `period` 0 is the whole run and 1 to 12 are months. The map, table and charts read this |
| `site_rankings` | suitable sites in order |
| `telemetry_readings` | sensor readings |
| `control_commands` | brake commands and who confirmed them |
| `configurations` | saved settings, every save is a new version |
| `audit_events` | log |

`site_results`, `site_periods` and `site_rankings` are linked to `simulation_runs` by `run_id`. If you delete a run its results go too, but only if foreign keys are on (`PRAGMA foreign_keys = ON`).

The columns are in `src/scpp/persistence/schema.sql`. Colums that end with `_json` are JSON text, and `net_scpp_output_kw` is empty when the model had no valid answer (`model_status` says why).

The next commands need the `sqlite3` tool. DB Browser for SQLite works too if you want something visual.

- **Look inside:** `sqlite3 var/scpp.sqlite3 "SELECT run_id, rank, site_id, mean_power_kw FROM site_rankings WHERE rank <= 3 ORDER BY run_id, rank"`
- **Backup:** `sqlite3 var/scpp.sqlite3 ".backup copy.sqlite3"`. Dont copy only the main file while the server is on, some data can still be in the `-wal` file.
- **Start again:** stop the server and delete the `scpp.sqlite3` files in `var`. All runs, readings and saved settings will be gone.
- Every run and sensor reading is kept, so the file gets bigger with time.
- Use the API from your GUI, not the file. The tables can change.
- To move to another database (like PostgreSQL) you have to change `src/scpp/persistence` and the SQL in `src/scpp/services`.

## Folders

- `src/scpp` the code
  - `api` web routes
  - `services` puts everything together
  - `simulation` the equations
  - `spatial` where you can build
  - `telemetry` sensors
  - `ingestion` reading csv files
  - `persistence` database
  - `domain` shared types
  - `gridfetch` downloads the satellite data
- `tests` the tests
- `data` the csv files

## Good to know

- Results are average power in kW, not energy (kWh).
- The sensors are simulated, there is no real plant.
- Power lines and nature reserves are drawn by hand, so they are only aproximate.
- Weather data is real. More about the sources in `data/README.md`.
