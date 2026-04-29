"""
motec_parser.py
---------------
Parses MoTeC i2 CSV exports into clean Pandas DataFrames.

MoTeC CSV structure:
  Rows 0-11  : key/value metadata pairs (Format, Venue, Vehicle, Driver, ...)
  Row  14    : column headers
  Row  15    : units
  Rows 16-17 : blank
  Row  18+   : float data (500 Hz)
"""

import re
import io
import hashlib
from datetime import datetime
from pathlib import Path
from typing import Optional

import pandas as pd


# ── Column rename map ────────────────────────────────────────────────────────
_RENAME = {
    "Time":                                  "time_s",
    "IMU Accel Lateral":                     "imu_lat_g",
    "IMU Accel Longitudinal":                "imu_lon_g",
    "IMU Accel Vertical":                    "imu_vert_g",
    "IMU Gyro Pitch":                        "imu_pitch_dps",
    "IMU Gyro Roll":                         "imu_roll_dps",
    "IMU Gyro Yaw":                          "imu_yaw_dps",
    "Vehicle Damper Position Front Left":    "damper_fl_pct",
    "Vehicle Damper Position Front Right":   "damper_fr_pct",
    "Vehicle Damper Position Rear Left":     "damper_rl_pct",
    "Vehicle Damper Position Rear Right":    "damper_rr_pct",
    "Vehicle Speed":                         "speed_kph",
    "Engine Speed":                          "rpm",
}

# Friendly display names used in UI
DISPLAY_NAMES = {
    "time_s":          "Time (s)",
    "imu_lat_g":       "Lateral G",
    "imu_lon_g":       "Longitudinal G",
    "imu_vert_g":      "Vertical G",
    "imu_pitch_dps":   "Gyro Pitch (°/s)",
    "imu_roll_dps":    "Gyro Roll (°/s)",
    "imu_yaw_dps":     "Gyro Yaw (°/s)",
    "damper_fl_pct":   "Damper FL (%)",
    "damper_fr_pct":   "Damper FR (%)",
    "damper_rl_pct":   "Damper RL (%)",
    "damper_rr_pct":   "Damper RR (%)",
    "speed_kph":       "Vehicle Speed (km/h)",
    "rpm":             "Engine RPM",
}

SENSOR_COLS = [c for c in DISPLAY_NAMES if c != "time_s"]

# Units for each internal column
UNITS = {
    "time_s": "s", "imu_lat_g": "G", "imu_lon_g": "G", "imu_vert_g": "G",
    "imu_pitch_dps": "°/s", "imu_roll_dps": "°/s", "imu_yaw_dps": "°/s",
    "damper_fl_pct": "%", "damper_fr_pct": "%", "damper_rl_pct": "%", "damper_rr_pct": "%",
    "speed_kph": "km/h", "rpm": "rpm",
}


def _parse_metadata(lines: list[str]) -> dict:
    """Extract key/value pairs from the MoTeC header rows."""
    meta = {}
    for line in lines[:14]:
        # Strip quotes and split on comma
        parts = [p.strip().strip('"') for p in line.split(",")]
        parts = [p for p in parts if p]
        if len(parts) >= 2:
            meta[parts[0]] = parts[1]
        elif len(parts) == 1 and parts[0]:
            meta[parts[0]] = ""
    return meta


def _infer_config(filename: str) -> str:
    """
    Infer setup config label from filename.
    Examples: diego_baseline_1 → baseline_1, emmet_minus_3 → minus_3
    """
    stem = Path(filename).stem.lower()
    # Strip driver prefix (first word before underscore)
    parts = stem.split("_", 1)
    return parts[1] if len(parts) > 1 else stem


def _infer_ride_height(config: str) -> Optional[int]:
    """Return ride height delta in mm, or None for baseline/acclimation."""
    m = re.search(r"minus_(\d+)", config)
    if m:
        return -int(m.group(1))
    if "baseline" in config:
        return 0
    return None


def parse_csv(filepath: str | Path) -> tuple[pd.DataFrame, dict]:
    """
    Parse a MoTeC i2 CSV export.

    Returns
    -------
    df : pd.DataFrame
        Clean time-series data with renamed columns.
    meta : dict
        Session metadata including driver, venue, date, config, sample_rate,
        duration_s, ride_height_mm, file_hash, parsed_at.
    """
    filepath = Path(filepath)
    raw = filepath.read_text(encoding="utf-8", errors="replace")
    lines = raw.splitlines()

    # ── Metadata ──────────────────────────────────────────────────────────
    raw_meta = _parse_metadata(lines)

    # Find header row (contains "Time")
    header_idx = None
    for i, line in enumerate(lines):
        if '"Time"' in line or line.startswith("Time,"):
            header_idx = i
            break
    if header_idx is None:
        raise ValueError(f"Could not locate header row in {filepath.name}")

    col_names = [c.strip().strip('"') for c in lines[header_idx].split(",")]

    # ── Data ──────────────────────────────────────────────────────────────
    # Data begins 4 rows after header (header, units, blank, blank)
    data_start = header_idx + 4
    data_text = "\n".join(lines[data_start:])
    df = pd.read_csv(
        io.StringIO(data_text),
        header=None,
        names=col_names,
        dtype=str,
        on_bad_lines="skip",
    )
    df = df.apply(pd.to_numeric, errors="coerce")
    # Drop rows where every sensor column is NaN (blank separator rows)
    sensor_cols_raw = [c for c in col_names if c != "Time"]
    df = df.dropna(subset=sensor_cols_raw, how="all").reset_index(drop=True)

    # Rename to internal names (only rename cols we know about)
    df = df.rename(columns={k: v for k, v in _RENAME.items() if k in df.columns})

    # ── Build metadata dict ────────────────────────────────────────────────
    config = _infer_config(filepath.name)
    driver_raw = raw_meta.get("Driver", "Unknown")
    # MoTeC sometimes inlines extra fields into driver value; grab first token
    driver = driver_raw.split(",")[0].strip().strip('"').title()

    # Parse log date
    log_date_str = raw_meta.get("Log Date", "")
    try:
        log_date = datetime.strptime(log_date_str, "%m/%d/%Y").date().isoformat()
    except Exception:
        log_date = log_date_str

    sample_rate_str = raw_meta.get("Sample Rate", "0").split()[0]
    try:
        sample_rate = float(sample_rate_str)
    except Exception:
        sample_rate = 0.0

    duration_str = raw_meta.get("Duration", "0").split()[0]
    try:
        duration_s = float(duration_str)
    except Exception:
        duration_s = float(df["time_s"].max()) if "time_s" in df.columns else 0.0

    file_hash = hashlib.md5(filepath.read_bytes()).hexdigest()[:10]

    meta = {
        "session_id":     file_hash,
        "filename":       filepath.name,
        "driver":         driver,
        "vehicle":        raw_meta.get("Vehicle", "Unknown"),
        "venue":          raw_meta.get("Venue", "Unknown"),
        "log_date":       log_date,
        "log_time":       raw_meta.get("Log Time", ""),
        "comment":        raw_meta.get("Comment", ""),
        "session_tag":    raw_meta.get("Session", ""),
        "config":         config,
        "ride_height_mm": _infer_ride_height(config),
        "sample_rate_hz": sample_rate,
        "duration_s":     duration_s,
        "row_count":      len(df),
        "columns":        list(df.columns),
        "file_hash":      file_hash,
        "parsed_at":      datetime.utcnow().isoformat(),
    }

    return df, meta
