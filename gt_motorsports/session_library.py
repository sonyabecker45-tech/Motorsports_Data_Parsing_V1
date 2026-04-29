"""
session_library.py
------------------
Manages the on-disk session library.

Structure
---------
sessions/
  <session_id>.parquet     — cleaned time-series data
  index.json               — catalog of all sessions with metadata + health flags
"""

import json
from pathlib import Path
from typing import Optional

import pandas as pd
import yaml

from motec_parser import parse_csv, SENSOR_COLS

SESSIONS_DIR = Path(__file__).parent / "sessions"
INDEX_FILE   = SESSIONS_DIR / "index.json"
LIMITS_FILE  = Path(__file__).parent / "sensor_limits.yaml"

SESSIONS_DIR.mkdir(exist_ok=True)


# ── Sensor limits ─────────────────────────────────────────────────────────────

def load_limits() -> dict:
    with open(LIMITS_FILE) as f:
        return yaml.safe_load(f)["sensors"]


def validate_session(df: pd.DataFrame, limits: Optional[dict] = None) -> dict:
    """
    Run sensor health checks against limits.

    Returns a dict of column → {status, details} where status is
    'ok', 'warn', or 'error'.
    """
    if limits is None:
        limits = load_limits()

    health = {}
    for col in SENSOR_COLS:
        if col not in df.columns:
            health[col] = {"status": "missing", "details": "Column not present in file"}
            continue

        series = df[col].dropna()
        if series.empty:
            health[col] = {"status": "error", "details": "All values are NaN"}
            continue

        lim = limits.get(col, {})
        issues = []

        # Range check
        lo, hi = lim.get("min"), lim.get("max")
        if lo is not None and float(series.min()) < lo:
            issues.append(f"min {series.min():.2f} < limit {lo}")
        if hi is not None and float(series.max()) > hi:
            issues.append(f"max {series.max():.2f} > limit {hi}")

        # Idle zero-offset check (for dampers)
        idle_lo = lim.get("expected_idle_min")
        idle_hi = lim.get("expected_idle_max")
        if idle_lo is not None and idle_hi is not None:
            median = float(series.median())
            if not (idle_lo <= median <= idle_hi):
                issues.append(f"median {median:.2f} outside idle band [{idle_lo}, {idle_hi}]")

        # Flatline check — std of 0 on a sensor that should move is suspicious
        if col.startswith("damper") and float(series.std()) < 0.05:
            issues.append(f"std {series.std():.3f} — sensor may be inactive")

        flag = lim.get("flag_level", "warn")
        if issues:
            health[col] = {
                "status": flag,
                "details": "; ".join(issues),
                "actual_min": round(float(series.min()), 3),
                "actual_max": round(float(series.max()), 3),
                "actual_mean": round(float(series.mean()), 3),
                "actual_std":  round(float(series.std()), 3),
            }
        else:
            health[col] = {
                "status": "ok",
                "details": "Within expected range",
                "actual_min":  round(float(series.min()), 3),
                "actual_max":  round(float(series.max()), 3),
                "actual_mean": round(float(series.mean()), 3),
                "actual_std":  round(float(series.std()), 3),
            }

    return health


# ── Index ─────────────────────────────────────────────────────────────────────

def load_index() -> list[dict]:
    if not INDEX_FILE.exists():
        return []
    with open(INDEX_FILE) as f:
        return json.load(f)


def save_index(index: list[dict]) -> None:
    with open(INDEX_FILE, "w") as f:
        json.dump(index, f, indent=2, default=str)


def _session_in_index(index: list[dict], session_id: str) -> bool:
    return any(s["session_id"] == session_id for s in index)


# ── Main API ──────────────────────────────────────────────────────────────────

def ingest_file(filepath, force: bool = False) -> dict:
    """
    Parse a MoTeC CSV, run validation, save parquet + update index.

    Parameters
    ----------
    filepath : path-like
    force    : re-ingest even if session_id already in index

    Returns
    -------
    meta dict (with health flags populated)
    """
    from pathlib import Path
    filepath = Path(filepath)

    df, meta = parse_csv(filepath)
    sid = meta["session_id"]

    index = load_index()
    if _session_in_index(index, sid) and not force:
        # Return existing meta
        return next(s for s in index if s["session_id"] == sid)

    # Run health checks
    limits = load_limits()
    health = validate_session(df, limits)
    meta["health"] = health
    meta["health_summary"] = {
        "ok":      sum(1 for v in health.values() if v["status"] == "ok"),
        "warn":    sum(1 for v in health.values() if v["status"] == "warn"),
        "error":   sum(1 for v in health.values() if v["status"] == "error"),
        "missing": sum(1 for v in health.values() if v["status"] == "missing"),
    }

    # Save parquet
    parquet_path = SESSIONS_DIR / f"{sid}.parquet"
    df.to_parquet(parquet_path, index=False)
    meta["parquet_path"] = str(parquet_path)

    # Update index (remove old entry if force)
    index = [s for s in index if s["session_id"] != sid]
    index.append(meta)
    # Sort by date descending
    index.sort(key=lambda s: (s.get("log_date", ""), s.get("driver", "")), reverse=True)
    save_index(index)

    return meta


def load_session(session_id: str) -> pd.DataFrame:
    """Load a session's time-series DataFrame from parquet."""
    path = SESSIONS_DIR / f"{session_id}.parquet"
    if not path.exists():
        raise FileNotFoundError(f"Session {session_id} not found in library")
    return pd.read_parquet(path)


def get_session_meta(session_id: str) -> Optional[dict]:
    index = load_index()
    for s in index:
        if s["session_id"] == session_id:
            return s
    return None


def delete_session(session_id: str) -> None:
    parquet = SESSIONS_DIR / f"{session_id}.parquet"
    if parquet.exists():
        parquet.unlink()
    index = [s for s in load_index() if s["session_id"] != session_id]
    save_index(index)
