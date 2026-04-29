"""
pages/2_Compare.py
Multi-session overlay: time-series overlaid, stats table, G-G comparison,
damper histogram comparison.
"""

import pandas as pd
import streamlit as st

from session_library import load_index, load_session
from motec_parser import DISPLAY_NAMES, SENSOR_COLS
from chart_utils import time_series_chart, gg_diagram, damper_histogram, DRIVER_COLORS

st.set_page_config(page_title="Compare", page_icon="⚖️", layout="wide")
st.title("⚖️  Compare sessions")

index = load_index()
if not index:
    st.info("No sessions in library. Upload files on the Home page.")
    st.stop()

# ── Session selector ──────────────────────────────────────────────────────────
def session_label(s):
    return f"{s['driver']}  ·  {s['config']}  ·  {s['log_date']}"

selected_ids = st.multiselect(
    "Select 2–4 sessions to compare",
    options=[s["session_id"] for s in index],
    default=[s["session_id"] for s in index[:min(3, len(index))]],
    max_selections=4,
    format_func=lambda sid: session_label(next(s for s in index if s["session_id"] == sid)),
)

if len(selected_ids) < 2:
    st.info("Select at least 2 sessions to compare.")
    st.stop()

# Load data
sessions = []
for sid in selected_ids:
    meta = next(s for s in index if s["session_id"] == sid)
    df   = load_session(sid)
    sessions.append((df, meta))

# Color legend
st.markdown("**Legend**")
legend_html = "".join(
    f'<span style="display:inline-flex;align-items:center;gap:6px;margin-right:20px;font-size:13px;">'
    f'<span style="width:14px;height:14px;border-radius:50%;background:{DRIVER_COLORS[i % len(DRIVER_COLORS)]};display:inline-block"></span>'
    f'{meta["driver"]} — {meta["config"]}</span>'
    for i, (_, meta) in enumerate(sessions)
)
st.markdown(legend_html, unsafe_allow_html=True)
st.markdown("---")

# ── Options ───────────────────────────────────────────────────────────────────
col_o1, col_o2 = st.columns([3, 1])
with col_o1:
    available = [c for c in SENSOR_COLS if any(c in df.columns for df, _ in sessions)]
    defaults  = ["speed_kph", "rpm", "imu_lat_g", "imu_lon_g"]
    defaults  = [c for c in defaults if c in available]
    selected_channels = st.multiselect(
        "Channels to overlay",
        options=available,
        default=defaults,
        format_func=lambda c: DISPLAY_NAMES.get(c, c),
    )
with col_o2:
    normalize_time = st.checkbox("Normalize time to session start", value=True)

# ── Time-normalized data ──────────────────────────────────────────────────────
plot_sessions = []
for df, meta in sessions:
    pdf = df.copy()
    if normalize_time:
        pdf["time_s"] = pdf["time_s"] - float(pdf["time_s"].min())
    plot_sessions.append((pdf, meta))

# ── Overlay charts ────────────────────────────────────────────────────────────
if selected_channels:
    n_cols = 2
    for i in range(0, len(selected_channels), n_cols):
        cols = st.columns(n_cols)
        for j, ch in enumerate(selected_channels[i : i + n_cols]):
            with cols[j]:
                fig = time_series_chart(plot_sessions, ch, height=300)
                st.plotly_chart(fig, use_container_width=True)
else:
    st.info("Select at least one channel above.")

st.markdown("---")

# ── Stats comparison table ────────────────────────────────────────────────────
st.subheader("Stats comparison")

stat_data = []
for df, meta in sessions:
    row = {
        "Driver":  meta["driver"],
        "Config":  meta["config"],
        "Date":    meta["log_date"],
        "Duration (s)": meta["duration_s"],
    }
    for col in available:
        if col in df.columns:
            s = df[col].dropna()
            dn = DISPLAY_NAMES.get(col, col)
            row[f"{dn} max"]  = round(float(s.max()), 3)
            row[f"{dn} mean"] = round(float(s.mean()), 3)
    stat_data.append(row)

df_stats = pd.DataFrame(stat_data)
st.dataframe(df_stats, use_container_width=True, hide_index=True)

st.markdown("---")

# ── G-G diagram ───────────────────────────────────────────────────────────────
col_gg, col_damp = st.columns(2)

with col_gg:
    st.subheader("G-G diagram overlay")
    fig_gg = gg_diagram(plot_sessions, height=380)
    st.plotly_chart(fig_gg, use_container_width=True)

with col_damp:
    st.subheader("Damper distribution overlay")
    damper_opts = [c for c in ["damper_fl_pct","damper_fr_pct","damper_rl_pct","damper_rr_pct"]
                   if any(c in df.columns for df, _ in sessions)]
    if damper_opts:
        sel_d = st.selectbox("Corner", damper_opts, format_func=lambda c: DISPLAY_NAMES.get(c, c))
        fig_dh = damper_histogram(plot_sessions, corner=sel_d, height=360)
        st.plotly_chart(fig_dh, use_container_width=True)
    else:
        st.info("No damper channels found.")

st.markdown("---")

# ── Delta table (session A minus session B) ───────────────────────────────────
if len(sessions) == 2:
    st.subheader("Delta  (session 1 − session 2)")
    df1, meta1 = sessions[0]
    df2, meta2 = sessions[1]
    delta_rows = []
    for col in available:
        if col not in df1.columns or col not in df2.columns:
            continue
        s1, s2 = df1[col].dropna(), df2[col].dropna()
        d_max  = round(float(s1.max())  - float(s2.max()),  3)
        d_mean = round(float(s1.mean()) - float(s2.mean()), 3)
        delta_rows.append({
            "Channel":       DISPLAY_NAMES.get(col, col),
            "Δ max":  d_max,
            "Δ mean": d_mean,
        })
    df_delta = pd.DataFrame(delta_rows)
    st.dataframe(
        df_delta,
        use_container_width=True,
        hide_index=True,
        column_config={
            "Δ max":  st.column_config.NumberColumn(format="%.3f"),
            "Δ mean": st.column_config.NumberColumn(format="%.3f"),
        },
    )
    st.caption(f"Session 1: {meta1['driver']} — {meta1['config']} | Session 2: {meta2['driver']} — {meta2['config']}")
