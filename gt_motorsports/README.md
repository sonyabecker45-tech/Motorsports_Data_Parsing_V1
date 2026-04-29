# GT Motorsports Telemetry Dashboard

Georgia Tech FSAE F25/F26 — MoTeC i2 data platform built with Python + Streamlit.

## Features

| Page | What it does |
|---|---|
| **Home** | Upload MoTeC CSV exports, browse the session library |
| **Session Viewer** | Single-session deep dive: time-series, G-G diagram, damper histograms, stats table |
| **Compare** | Overlay 2–4 sessions on the same axes, delta table |
| **Setup Delta** | Ride height vs sensor metric trend lines per driver |
| **Sensor Health** | Traffic-light grid — every sensor × every session, drill-down details |

## Project structure

```
gt_motorsports/
├── app.py                   # Home page + upload
├── motec_parser.py          # MoTeC CSV → DataFrame
├── session_library.py       # Parquet store + session index
├── chart_utils.py           # Shared Plotly chart builders
├── sensor_limits.yaml       # Expected sensor ranges (edit as needed)
├── requirements.txt
├── pages/
│   ├── 1_Session_Viewer.py
│   ├── 2_Compare.py
│   ├── 3_Setup_Delta.py
│   └── 4_Sensor_Health.py
└── sessions/                # Auto-created at runtime
    ├── index.json           # Session catalog
    └── *.parquet            # One file per ingested session
```

## Local setup

```bash
# 1. Clone / copy this folder
cd gt_motorsports

# 2. Create a virtual environment (recommended)
python -m venv .venv
source .venv/bin/activate    # Windows: .venv\Scripts\activate

# 3. Install dependencies
pip install -r requirements.txt

# 4. Run
streamlit run app.py
```

The app opens at http://localhost:8501.

## Deploy to Streamlit Community Cloud (free, public URL)

1. Push this folder to a **public GitHub repository**.
2. Go to https://share.streamlit.io → "New app".
3. Point it at `app.py` in your repo.
4. Click "Deploy".

The `sessions/` folder is ephemeral on Community Cloud — uploaded files persist only for the session.
For persistent storage across team members, mount a shared volume or connect an S3 bucket.

## Adding new sessions

Drop any MoTeC i2 CSV export onto the Home page upload widget.
The parser handles the 12-row metadata header automatically.

## Updating sensor limits

Edit `sensor_limits.yaml` — no code changes needed.
Re-ingest a session (re-upload the CSV) to re-run validation with new limits.

## MoTeC CSV export steps

1. Open the session in MoTeC i2.
2. File → Export → Spreadsheet (CSV).
3. Ensure "Export all channels" is selected.
4. Save and upload to this app.

## Filename convention

The app infers setup config and ride height from the filename:

| Filename pattern | Config tag | Ride height |
|---|---|---|
| `<driver>_baseline_<n>.csv` | `baseline_<n>` | 0 mm |
| `<driver>_minus_<mm>.csv` | `minus_<mm>` | −`<mm>` mm |
| `<driver>_acclimation.csv` | `acclimation` | (excluded from delta) |

## Sensor channels (F25/F26)

| Internal name | Display | Unit |
|---|---|---|
| `imu_lat_g` | Lateral G | G |
| `imu_lon_g` | Longitudinal G | G |
| `imu_vert_g` | Vertical G | G |
| `imu_pitch_dps` | Gyro Pitch | °/s |
| `imu_roll_dps` | Gyro Roll | °/s |
| `imu_yaw_dps` | Gyro Yaw | °/s |
| `damper_fl_pct` | Damper FL | % |
| `damper_fr_pct` | Damper FR | % |
| `damper_rl_pct` | Damper RL | % |
| `damper_rr_pct` | Damper RR | % |
| `speed_kph` | Vehicle Speed | km/h |
| `rpm` | Engine RPM | rpm |

> **Known issue:** Damper FR reads ~11.6% at rest across all current sessions.
> This is a zero-offset calibration issue in MoTeC i2 — recalibrate the channel
> zero point before the next test session.
