"""
pages/1_Session_Viewer.py
Single-session deep dive: channel selector, time-series charts, G-G diagram,
damper histograms, session metadata panel.
"""

import streamlit as st
import plotly.graph_objects as go

from session_library import load_index, load_session
from motec_parser import DISPLAY_NAMES, SENSOR_COLS
from chart_utils import (
    time_series_chart, gg_diagram, damper_histogram, _plotly_layout, downsample
)

st.set_page_config(page_title="Session Viewer", page_icon="📈", layout="wide")

st.markdown("""
<style>
  .meta-row { display:flex; gap:24px; flex-wrap:wrap; margin-bottom:12px; }
  .meta-item { font-size:13px; color:#5F5E5A; }
  .meta-item strong { color:#2C2C2A; font-weight:500; }
  .status-ok    { color:#1D9E75; }
  .status-warn  { color:#BA7517; }
  .status-error { color:#E24B4A; }
</style>
""", unsafe_allow_html=True)

st.title("📈 Session Viewer")

index = load_index()
if not index:
    st.info("No sessions in library. Upload files on the Home page.")
    st.stop()

# ── Session selector ──────────────────────────────────────────────────────────
def session_label(s):
    return f"{s['driver']}  ·  {s['config']}  ·  {s['log_date']}  ({s['duration_s']:.0f} s)"

selected_id = st.selectbox(
    "Select session",
    options=[s["session_id"] for s in index],
    format_func=lambda sid: session_label(next(s for s in index if s["session_id"] == sid)),
)

meta = next(s for s in index if s["session_id"] == selected_id)
df   = load_session(selected_id)

# ── Metadata header ───────────────────────────────────────────────────────────
hs = meta.get("health_summary", {})
st.markdown(
    f"""<div class="meta-row">
      <span class="meta-item"><strong>Driver</strong> {meta['driver']}</span>
      <span class="meta-item"><strong>Vehicle</strong> {meta['vehicle']}</span>
      <span class="meta-item"><strong>Venue</strong> {meta['venue']}</span>
      <span class="meta-item"><strong>Date</strong> {meta['log_date']}  {meta['log_time']}</span>
      <span class="meta-item"><strong>Config</strong> {meta['config']}</span>
      <span class="meta-item"><strong>Duration</strong> {meta['duration_s']:.1f} s</span>
      <span class="meta-item"><strong>Sample rate</strong> {meta['sample_rate_hz']:.0f} Hz</span>
      <span class="meta-item"><strong>Rows</strong> {meta['row_count']:,}</span>
      <span class="meta-item">
        Health:
        <span class="status-ok">✅ {hs.get('ok',0)}</span>&nbsp;
        <span class="status-warn">⚠️ {hs.get('warn',0)}</span>&nbsp;
        <span class="status-error">🔴 {hs.get('error',0)}</span>
      </span>
    </div>""",
    unsafe_allow_html=True,
)

# Sensor warnings
health = meta.get("health", {})
bad = {k: v for k, v in health.items() if v["status"] in ("warn", "error")}
if bad:
    with st.expander(f"⚠️  {len(bad)} sensor alert(s) — click to review"):
        for col, info in bad.items():
            icon = "🔴" if info["status"] == "error" else "⚠️"
            st.markdown(
                f"{icon} **{DISPLAY_NAMES.get(col, col)}** — {info['details']}"
            )

st.markdown("---")

# ── Time window ───────────────────────────────────────────────────────────────
t_min = float(df["time_s"].min())
t_max = float(df["time_s"].max())
col_tw1, col_tw2 = st.columns(2)
with col_tw1:
    t_start = st.slider("Start time (s)", t_min, t_max, t_min, step=0.5)
with col_tw2:
    t_end   = st.slider("End time (s)", t_min, t_max, t_max, step=0.5)

df_window = df[(df["time_s"] >= t_start) & (df["time_s"] <= t_end)]

# ── Channel selector ──────────────────────────────────────────────────────────
st.subheader("Time-series channels")
available = [c for c in SENSOR_COLS if c in df.columns]
defaults  = ["speed_kph", "rpm", "imu_lat_g", "imu_lon_g"]
defaults  = [c for c in defaults if c in available]
selected_channels = st.multiselect(
    "Channels to display",
    options=available,
    default=defaults,
    format_func=lambda c: DISPLAY_NAMES.get(c, c),
)

# ── Time-series charts ────────────────────────────────────────────────────────
if selected_channels:
    n_cols = 2
    for i in range(0, len(selected_channels), n_cols):
        cols = st.columns(n_cols)
        for j, ch in enumerate(selected_channels[i : i + n_cols]):
            with cols[j]:
                fig = time_series_chart([(df_window, meta)], ch, height=280, show_legend=False)
                st.plotly_chart(fig, use_container_width=True)
else:
    st.info("Select at least one channel above.")

st.markdown("---")

# ── G-G diagram ───────────────────────────────────────────────────────────────
col_gg, col_damp = st.columns(2)

with col_gg:
    st.subheader("G-G diagram")
    if "imu_lat_g" in df.columns and "imu_lon_g" in df.columns:
        fig_gg = gg_diagram([(df_window, meta)], height=360)
        st.plotly_chart(fig_gg, use_container_width=True)
    else:
        st.info("IMU channels not available.")

with col_damp:
    st.subheader("Damper distributions")
    damper_channels = [c for c in ["damper_fl_pct","damper_fr_pct","damper_rl_pct","damper_rr_pct"]
                       if c in df.columns]
    sel_damper = st.selectbox(
        "Corner",
        damper_channels,
        format_func=lambda c: DISPLAY_NAMES.get(c, c),
    )
    if sel_damper:
        fig_damp = damper_histogram([(df_window, meta)], corner=sel_damper, height=340)
        st.plotly_chart(fig_damp, use_container_width=True)

st.markdown("---")

# ── Summary stats table ───────────────────────────────────────────────────────
st.subheader("Channel statistics")
stat_rows = []
for col in available:
    s = df_window[col].dropna()
    if s.empty:
        continue
    h_info = health.get(col, {})
    status_icon = {"ok": "✅", "warn": "⚠️", "error": "🔴", "missing": "❓"}.get(
        h_info.get("status", "ok"), "✅"
    )
    stat_rows.append({
        "Channel": DISPLAY_NAMES.get(col, col),
        "Min":     round(float(s.min()), 3),
        "Max":     round(float(s.max()), 3),
        "Mean":    round(float(s.mean()), 3),
        "Std":     round(float(s.std()), 3),
        "Status":  f"{status_icon} {h_info.get('status','ok')}",
    })

import pandas as pd
st.dataframe(
    pd.DataFrame(stat_rows),
    use_container_width=True,
    hide_index=True,
    column_config={
        "Channel": st.column_config.TextColumn(width="medium"),
        "Status":  st.column_config.TextColumn(width="small"),
    },
)
