"""
pages/3_Setup_Delta.py
Setup delta analysis: how sensor stats change across ride height configurations.
Plots each sensor metric as a function of ride_height_mm, grouped by driver.
"""

import pandas as pd
import streamlit as st

from session_library import load_index
from motec_parser import DISPLAY_NAMES, SENSOR_COLS
from chart_utils import setup_delta_chart, stats_bar_chart

st.set_page_config(page_title="Setup Delta", page_icon="🔧", layout="wide")
st.title("🔧 Setup Delta")
st.caption(
    "Compare how sensor behaviour changes across ride height configurations. "
    "Only sessions with a numeric ride height (baseline = 0 mm, minus_3 = −3 mm, etc.) are included."
)

index = load_index()
if not index:
    st.info("No sessions in library. Upload files on the Home page.")
    st.stop()

# Sessions with known ride height only
rh_sessions = [s for s in index if s.get("ride_height_mm") is not None]

if not rh_sessions:
    st.warning(
        "No sessions with parseable ride height configs found. "
        "Filenames should follow the pattern `<driver>_baseline_<n>.csv` or `<driver>_minus_<mm>.csv`."
    )
    st.stop()

# ── Filter ────────────────────────────────────────────────────────────────────
drivers = sorted({s["driver"] for s in rh_sessions})
sel_drivers = st.multiselect("Filter by driver", drivers, default=drivers)
rh_sessions_f = [s for s in rh_sessions if s["driver"] in sel_drivers]

if not rh_sessions_f:
    st.info("No sessions match the current filter.")
    st.stop()

# ── Channel + stat selector ───────────────────────────────────────────────────
col_s1, col_s2 = st.columns(2)
available_channels = [c for c in SENSOR_COLS
                      if any(c in s.get("health", {}) for s in rh_sessions_f)]
with col_s1:
    channel = st.selectbox(
        "Sensor channel",
        available_channels,
        format_func=lambda c: DISPLAY_NAMES.get(c, c),
        index=available_channels.index("speed_kph") if "speed_kph" in available_channels else 0,
    )
with col_s2:
    stat = st.selectbox(
        "Statistic",
        ["actual_max", "actual_mean", "actual_std"],
        format_func=lambda s: s.replace("actual_", "").title(),
    )

# ── Main trend chart ──────────────────────────────────────────────────────────
st.subheader(f"{DISPLAY_NAMES.get(channel, channel)} vs ride height")
fig = setup_delta_chart(rh_sessions_f, channel, stat=stat, height=380)
st.plotly_chart(fig, use_container_width=True)

st.caption(
    "Baseline = 0 mm (stock ride height). Negative values = car lowered. "
    "Lines connect configurations in order of increasing lowering per driver."
)

st.markdown("---")

# ── Multi-channel delta summary ───────────────────────────────────────────────
st.subheader("All channels — delta from baseline")

# For each driver, compute delta of each stat relative to their baseline session
baseline_by_driver = {
    s["driver"]: s for s in rh_sessions_f if s.get("ride_height_mm") == 0
}

if not baseline_by_driver:
    st.info("No baseline (0 mm) sessions found for selected drivers — delta table requires a baseline.")
else:
    delta_rows = []
    for s in rh_sessions_f:
        if s.get("ride_height_mm") == 0:
            continue  # skip baselines themselves
        base = baseline_by_driver.get(s["driver"])
        if not base:
            continue
        row = {
            "Driver":    s["driver"],
            "Config":    s["config"],
            "Δ ride height (mm)": s["ride_height_mm"],
        }
        for col in available_channels:
            bval = base.get("health", {}).get(col, {}).get(stat)
            cval = s.get("health", {}).get(col, {}).get(stat)
            if bval is not None and cval is not None and bval != 0:
                pct = round((cval - bval) / abs(bval) * 100, 1)
                row[f"{DISPLAY_NAMES.get(col, col)} Δ%"] = pct
        delta_rows.append(row)

    if delta_rows:
        df_delta = pd.DataFrame(delta_rows)
        # Highlight positive/negative deltas
        st.dataframe(df_delta, use_container_width=True, hide_index=True)
        st.caption(
            f"Δ% = (config − baseline) / |baseline| × 100.  "
            f"Stat used: **{stat.replace('actual_', '')}**."
        )
    else:
        st.info("Not enough data to compute deltas.")

st.markdown("---")

# ── Per-channel bar charts (all configs side by side) ─────────────────────────
st.subheader("Bar comparison across all configs")
bar_channels = st.multiselect(
    "Channels",
    available_channels,
    default=available_channels[:4],
    format_func=lambda c: DISPLAY_NAMES.get(c, c),
)
if bar_channels:
    n_cols = 2
    for i in range(0, len(bar_channels), n_cols):
        cols = st.columns(n_cols)
        for j, ch in enumerate(bar_channels[i : i + n_cols]):
            with cols[j]:
                fig_b = stats_bar_chart(
                    rh_sessions_f, ch,
                    stat=stat.replace("actual_", ""),
                    height=280,
                )
                st.plotly_chart(fig_b, use_container_width=True)
