"""
pages/4_Sensor_Health.py
Traffic-light sensor health dashboard.
Grid: rows = sessions, cols = sensor channels.
Click any cell to drill into details.
"""

import pandas as pd
import streamlit as st

from session_library import load_index, load_limits
from motec_parser import DISPLAY_NAMES, SENSOR_COLS

st.set_page_config(page_title="Sensor Health", page_icon="🩺", layout="wide")
st.title("🩺 Sensor Health")
st.caption("Traffic-light health check for every sensor across all sessions.")

index = load_index()
if not index:
    st.info("No sessions in library. Upload files on the Home page.")
    st.stop()

STATUS_ICON = {"ok": "✅", "warn": "⚠️", "error": "🔴", "missing": "❓"}
STATUS_ORDER = {"error": 0, "warn": 1, "missing": 2, "ok": 3}

# ── Summary bar ───────────────────────────────────────────────────────────────
total_ok    = sum(s.get("health_summary", {}).get("ok",    0) for s in index)
total_warn  = sum(s.get("health_summary", {}).get("warn",  0) for s in index)
total_error = sum(s.get("health_summary", {}).get("error", 0) for s in index)

c1, c2, c3, c4 = st.columns(4)
c1.metric("Sessions", len(index))
c2.metric("✅ Checks passing", total_ok)
c3.metric("⚠️ Warnings",       total_warn)
c4.metric("🔴 Errors",         total_error)

st.markdown("---")

# ── Filter ────────────────────────────────────────────────────────────────────
col_f1, col_f2 = st.columns(2)
with col_f1:
    drivers = sorted({s["driver"] for s in index})
    sel_drivers = st.multiselect("Filter by driver", drivers, default=drivers)
with col_f2:
    show_only = st.selectbox("Show", ["All", "Errors only", "Warnings & errors"])

filtered = [s for s in index if s["driver"] in sel_drivers]

# ── Traffic-light grid ────────────────────────────────────────────────────────
st.subheader("Health grid")

# Column headers
channel_labels = [DISPLAY_NAMES.get(c, c) for c in SENSOR_COLS]

grid_rows = []
for s in filtered:
    health = s.get("health", {})
    row = {
        "Session": f"{s['driver']} — {s['config']} ({s['log_date']})",
    }
    for col in SENSOR_COLS:
        info = health.get(col, {"status": "missing"})
        status = info.get("status", "missing")
        icon = STATUS_ICON.get(status, "❓")
        row[DISPLAY_NAMES.get(col, col)] = icon
    grid_rows.append(row)

if not grid_rows:
    st.info("No sessions match the current filter.")
    st.stop()

df_grid = pd.DataFrame(grid_rows)

# Apply "errors/warnings only" filter — hide rows that are all-green
if show_only == "Errors only":
    def has_error(row):
        return any(v == "🔴" for v in row[1:])
    df_grid = df_grid[df_grid.apply(has_error, axis=1)]
elif show_only == "Warnings & errors":
    def has_issue(row):
        return any(v in ("🔴", "⚠️") for v in row[1:])
    df_grid = df_grid[df_grid.apply(has_issue, axis=1)]

st.dataframe(
    df_grid,
    use_container_width=True,
    hide_index=True,
    column_config={
        "Session": st.column_config.TextColumn(width="large"),
        **{col: st.column_config.TextColumn(col, width="small") for col in channel_labels},
    },
)

st.markdown("---")

# ── Drill-down ────────────────────────────────────────────────────────────────
st.subheader("Drill into a session")

sel_session_id = st.selectbox(
    "Session",
    options=[s["session_id"] for s in filtered],
    format_func=lambda sid: next(
        f"{s['driver']} — {s['config']} ({s['log_date']})" for s in filtered if s["session_id"] == sid
    ),
)
sel_meta = next(s for s in filtered if s["session_id"] == sel_session_id)
health   = sel_meta.get("health", {})
limits   = load_limits()

detail_rows = []
for col in SENSOR_COLS:
    info  = health.get(col, {"status": "missing", "details": "Not in index"})
    lim   = limits.get(col, {})
    status = info.get("status", "missing")
    detail_rows.append({
        "Channel":        DISPLAY_NAMES.get(col, col),
        "Status":         f"{STATUS_ICON.get(status,'')} {status}",
        "Actual min":     info.get("actual_min",  "—"),
        "Actual max":     info.get("actual_max",  "—"),
        "Actual mean":    info.get("actual_mean", "—"),
        "Actual std":     info.get("actual_std",  "—"),
        "Expected min":   lim.get("min", "—"),
        "Expected max":   lim.get("max", "—"),
        "Details":        info.get("details", "—"),
    })

detail_rows.sort(key=lambda r: STATUS_ORDER.get(r["Status"].split()[-1], 3))

st.dataframe(
    pd.DataFrame(detail_rows),
    use_container_width=True,
    hide_index=True,
    column_config={
        "Channel":  st.column_config.TextColumn(width="medium"),
        "Status":   st.column_config.TextColumn(width="small"),
        "Details":  st.column_config.TextColumn(width="large"),
    },
)

st.markdown("---")

# ── Sensor reference card ─────────────────────────────────────────────────────
st.subheader("Sensor reference — expected ranges")
ref_rows = []
for col in SENSOR_COLS:
    lim = limits.get(col, {})
    notes = lim.get("notes", "")
    ref_rows.append({
        "Channel":      DISPLAY_NAMES.get(col, col),
        "Unit":         lim.get("unit", ""),
        "Min":          lim.get("min", ""),
        "Max":          lim.get("max", ""),
        "Flag level":   lim.get("flag_level", "warn"),
        "Notes":        notes,
    })
st.dataframe(pd.DataFrame(ref_rows), use_container_width=True, hide_index=True)
