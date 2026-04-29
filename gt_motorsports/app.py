"""
app.py  —  GT Motorsports Telemetry Dashboard
Home page: upload new sessions + browse the session library.
"""

import tempfile
from pathlib import Path

import pandas as pd
import streamlit as st

from session_library import ingest_file, load_index, delete_session

# ── Page config ───────────────────────────────────────────────────────────────
st.set_page_config(
    page_title="GT Motorsports Telemetry",
    page_icon="🏎",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ── Shared styles ─────────────────────────────────────────────────────────────
st.markdown("""
<style>
  .status-ok      { color: #1D9E75; font-weight: 500; }
  .status-warn    { color: #BA7517; font-weight: 500; }
  .status-error   { color: #E24B4A; font-weight: 500; }
  .status-missing { color: #888780; font-weight: 500; }
  .metric-card {
    background: var(--background-color);
    border: 1px solid rgba(128,128,128,0.15);
    border-radius: 10px;
    padding: 14px 18px;
    margin-bottom: 4px;
  }
  .session-tag {
    background: rgba(127,119,221,0.12);
    color: #534AB7;
    border-radius: 5px;
    padding: 2px 8px;
    font-size: 12px;
    font-weight: 500;
    margin-left: 6px;
  }
</style>
""", unsafe_allow_html=True)


# ── Sidebar ───────────────────────────────────────────────────────────────────
with st.sidebar:
    st.image("https://gt.gatech.edu/themes/custom/gt_theme/img/logo.svg",
             width=120, caption="Georgia Tech Motorsports")
    st.markdown("---")
    st.caption("Navigation")
    st.page_link("app.py",                        label="🏠 Home",           )
    st.page_link("pages/1_Session_Viewer.py",     label="📈 Session Viewer"  )
    st.page_link("pages/2_Compare.py",            label="⚖️  Compare"         )
    st.page_link("pages/3_Setup_Delta.py",        label="🔧 Setup Delta"     )
    st.page_link("pages/4_Sensor_Health.py",      label="🩺 Sensor Health"   )
    st.markdown("---")
    st.caption(f"Sessions in library: **{len(load_index())}**")


# ── Header ────────────────────────────────────────────────────────────────────
st.title("🏎  GT Motorsports Telemetry")
st.caption("Georgia Tech FSAE — F25/F26 Data Platform")

# ── Upload ────────────────────────────────────────────────────────────────────
st.subheader("Upload sessions")
uploaded = st.file_uploader(
    "Drop MoTeC CSV exports here",
    type=["csv"],
    accept_multiple_files=True,
    help="Exported from MoTeC i2 via File → Export → CSV",
)

if uploaded:
    progress = st.progress(0, text="Ingesting…")
    results = []
    for i, f in enumerate(uploaded):
        progress.progress((i + 1) / len(uploaded), text=f"Parsing {f.name}…")
        with tempfile.NamedTemporaryFile(suffix=".csv", delete=False) as tmp:
            tmp.write(f.read())
            tmp_path = tmp.name
        try:
            meta = ingest_file(tmp_path)
            results.append(("✅", f.name, meta["driver"], meta["config"],
                            meta["duration_s"], meta["health_summary"]))
        except Exception as e:
            results.append(("❌", f.name, "—", "—", 0, str(e)))
        Path(tmp_path).unlink(missing_ok=True)
    progress.empty()

    st.success(f"Ingested {len(results)} file(s)")
    for status, fname, driver, config, dur, hs in results:
        if status == "✅":
            ok, w, err = hs["ok"], hs["warn"], hs["error"]
            st.write(
                f"{status} **{fname}** — {driver}, {config}, {dur:.0f} s  "
                f"| health: <span class='status-ok'>{ok} ok</span> "
                f"<span class='status-warn'>{w} warn</span> "
                f"<span class='status-error'>{err} err</span>",
                unsafe_allow_html=True,
            )
        else:
            st.error(f"{status} {fname} — {hs}")
    st.rerun()


# ── Session library ───────────────────────────────────────────────────────────
st.subheader("Session library")
index = load_index()

if not index:
    st.info("No sessions loaded yet. Upload MoTeC CSV files above.")
    st.stop()

# Filter controls
col_f1, col_f2, col_f3 = st.columns(3)
drivers  = sorted({s["driver"] for s in index})
vehicles = sorted({s["vehicle"] for s in index})
with col_f1:
    sel_drivers = st.multiselect("Filter by driver", drivers, default=drivers)
with col_f2:
    sel_vehicles = st.multiselect("Filter by vehicle", vehicles, default=vehicles)
with col_f3:
    sort_by = st.selectbox("Sort by", ["Date (newest)", "Date (oldest)", "Driver", "Duration"])

filtered = [
    s for s in index
    if s["driver"] in sel_drivers and s["vehicle"] in sel_vehicles
]

sort_map = {
    "Date (newest)":  lambda s: s.get("log_date", ""),
    "Date (oldest)":  lambda s: s.get("log_date", ""),
    "Driver":         lambda s: s.get("driver", ""),
    "Duration":       lambda s: s.get("duration_s", 0),
}
filtered.sort(key=sort_map[sort_by], reverse=(sort_by != "Date (oldest)"))

# Table
rows = []
for s in filtered:
    hs = s.get("health_summary", {})
    health_str = (
        f"✅ {hs.get('ok',0)}  "
        f"⚠️ {hs.get('warn',0)}  "
        f"🔴 {hs.get('error',0)}"
    )
    rows.append({
        "Driver":   s["driver"],
        "Config":   s["config"],
        "Vehicle":  s["vehicle"],
        "Venue":    s["venue"],
        "Date":     s["log_date"],
        "Duration": f"{s['duration_s']:.0f} s",
        "Rows":     f"{s['row_count']:,}",
        "Health":   health_str,
        "ID":       s["session_id"],
    })

df_table = pd.DataFrame(rows)
st.dataframe(
    df_table.drop(columns=["ID"]),
    use_container_width=True,
    hide_index=True,
    column_config={
        "Health": st.column_config.TextColumn("Health", width="medium"),
        "Duration": st.column_config.TextColumn("Duration", width="small"),
    },
)

# Delete sessions
with st.expander("🗑 Delete sessions"):
    del_ids = st.multiselect(
        "Select sessions to remove",
        options=[s["session_id"] for s in filtered],
        format_func=lambda sid: next(
            f"{s['driver']} — {s['config']} ({s['log_date']})"
            for s in filtered if s["session_id"] == sid
        ),
    )
    if del_ids and st.button("Delete selected", type="secondary"):
        for sid in del_ids:
            delete_session(sid)
        st.rerun()
