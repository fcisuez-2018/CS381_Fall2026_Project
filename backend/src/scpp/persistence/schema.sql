CREATE TABLE IF NOT EXISTS simulation_runs (
    run_id TEXT PRIMARY KEY,
    started_at TEXT NOT NULL,
    finished_at TEXT,
    status TEXT NOT NULL CHECK (status IN ('running','completed','failed')),
    source_description TEXT NOT NULL,
    data_origin TEXT NOT NULL CHECK (data_origin IN ('REAL','REAL_WITH_ASSUMPTIONS','SYNTHETIC')),
    model_id TEXT NOT NULL,
    parameter_set TEXT NOT NULL,
    config_json TEXT NOT NULL,
    rows_total INTEGER CHECK (rows_total IS NULL OR rows_total >= 0),
    rows_read INTEGER NOT NULL DEFAULT 0 CHECK (rows_read >= 0),
    rows_handled INTEGER NOT NULL DEFAULT 0 CHECK (rows_handled >= 0),
    rows_processed INTEGER NOT NULL DEFAULT 0 CHECK (rows_processed >= 0),
    error_summary TEXT
);
CREATE INDEX IF NOT EXISTS idx_runs_started ON simulation_runs(started_at);

-- net_scpp_output_kw is NULL if there is no valid result, see model_status
CREATE TABLE IF NOT EXISTS site_results (
    result_id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT NOT NULL REFERENCES simulation_runs(run_id) ON DELETE CASCADE,
    site_id TEXT NOT NULL,
    latitude REAL NOT NULL CHECK (latitude BETWEEN -90 AND 90),
    longitude REAL NOT NULL CHECK (longitude BETWEEN -180 AND 180),
    timestamp TEXT NOT NULL,
    collector_dt_k REAL,
    outlet_wind_eff REAL,
    net_scpp_output_kw REAL,
    model_status TEXT NOT NULL,
    wind_speed_ms REAL,
    slope_deg REAL,
    grid_distance_dataset_km REAL,
    grid_distance_computed_km REAL,
    grid_rule_conflict INTEGER CHECK (grid_rule_conflict IS NULL OR grid_rule_conflict IN (0,1)),
    eligibility_status TEXT NOT NULL CHECK (eligibility_status IN ('eligible','excluded','unknown')),
    exclusion_reasons_json TEXT NOT NULL DEFAULT '[]',
    missing_inputs_json TEXT NOT NULL DEFAULT '[]',
    source_catalog TEXT,
    irradiance_w_m2 REAL,
    air_temp_c REAL,
    relative_humidity_pct REAL,
    aerosol_depth REAL,
    air_velocity_m_s REAL,
    elevation_m REAL,
    land_cover_class INTEGER,
    in_reserve INTEGER,
    UNIQUE(run_id, site_id, timestamp)
);

-- averages per site, period 0 = whole run, 1 to 12 = month
CREATE TABLE IF NOT EXISTS site_periods (
    run_id TEXT NOT NULL REFERENCES simulation_runs(run_id) ON DELETE CASCADE,
    period INTEGER NOT NULL CHECK (period BETWEEN 0 AND 12),
    site_id TEXT NOT NULL,
    region TEXT,
    latitude REAL NOT NULL,
    longitude REAL NOT NULL,
    irradiance REAL,
    air_temp_c REAL,
    wind_ms REAL,
    humidity_pct REAL,
    aerosol REAL,
    source TEXT,
    elevation_m REAL,
    slope_deg REAL,
    land_cover_class INTEGER,
    in_reserve INTEGER,
    grid_distance_dataset_km REAL,
    grid_distance_computed_km REAL,
    grid_rule_conflict INTEGER,
    delta_t_k REAL,
    air_speed_ms REAL,
    power_kw REAL,
    status TEXT NOT NULL,
    failed_rules_json TEXT NOT NULL DEFAULT '[]',
    PRIMARY KEY (run_id, period, site_id)
) WITHOUT ROWID;

CREATE TABLE IF NOT EXISTS site_rankings (
    ranking_id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT NOT NULL REFERENCES simulation_runs(run_id) ON DELETE CASCADE,
    rank INTEGER NOT NULL CHECK (rank > 0),
    site_id TEXT NOT NULL,
    mean_power_kw REAL NOT NULL,
    eligible_observations INTEGER NOT NULL CHECK (eligible_observations >= 0),
    total_observations INTEGER NOT NULL CHECK (total_observations >= eligible_observations),
    suitability_score REAL,
    criterion_scores_json TEXT NOT NULL DEFAULT '{}',
    missing_criteria_json TEXT NOT NULL DEFAULT '[]',
    UNIQUE(run_id, rank),
    UNIQUE(run_id, site_id)
);

CREATE TABLE IF NOT EXISTS telemetry_readings (
    telemetry_id INTEGER PRIMARY KEY AUTOINCREMENT,
    sensor_id TEXT NOT NULL,
    site_id TEXT NOT NULL,
    station TEXT NOT NULL CHECK (station IN ('collector_perimeter','chimney_base','turbine_hub')),
    sequence INTEGER NOT NULL CHECK (sequence >= 0),
    out_of_order INTEGER NOT NULL DEFAULT 0 CHECK (out_of_order IN (0,1)),
    observed_at TEXT NOT NULL,
    received_at TEXT NOT NULL,
    temperature_c REAL,
    pressure_drop_pa REAL,
    turbine_rpm REAL,
    wind_speed_ms REAL,
    relative_humidity_pct REAL CHECK (relative_humidity_pct IS NULL OR relative_humidity_pct BETWEEN 0 AND 100),
    brake_engaged INTEGER CHECK (brake_engaged IS NULL OR brake_engaged IN (0,1)),
    simulated INTEGER NOT NULL DEFAULT 0 CHECK (simulated IN (0,1)),
    irradiance_w_m2 REAL,
    air_speed_ms REAL,
    power_kw REAL
);

CREATE INDEX IF NOT EXISTS idx_telemetry_observed ON telemetry_readings(observed_at);

CREATE TABLE IF NOT EXISTS control_commands (
    command_id TEXT PRIMARY KEY,
    command TEXT NOT NULL CHECK (command IN ('brake','release_brake')),
    target TEXT NOT NULL,
    reason TEXT,
    issued_at TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('failed','delivered','acknowledged')),
    delivered_to_json TEXT NOT NULL DEFAULT '[]',
    acknowledged_by_json TEXT NOT NULL DEFAULT '[]',
    acknowledged_at TEXT,
    error TEXT
);

CREATE TABLE IF NOT EXISTS configurations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    config_id TEXT NOT NULL,
    version INTEGER NOT NULL CHECK (version > 0),
    name TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    UNIQUE(config_id, version)
);

CREATE TABLE IF NOT EXISTS audit_events (
    audit_id INTEGER PRIMARY KEY AUTOINCREMENT,
    occurred_at TEXT NOT NULL,
    actor TEXT NOT NULL,
    event_type TEXT NOT NULL,
    entity_type TEXT,
    entity_id TEXT,
    severity TEXT NOT NULL DEFAULT 'INFO',
    details_json TEXT NOT NULL DEFAULT '{}'
);
CREATE INDEX IF NOT EXISTS idx_audit_entity ON audit_events(entity_id);
