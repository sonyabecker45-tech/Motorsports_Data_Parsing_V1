"""
chart_utils.py
--------------
Shared Plotly chart builders used across all Streamlit pages.
"""

import plotly.graph_objects as go
import plotly.express as px
import pandas as pd
import numpy as np
from motec_parser import DISPLAY_NAMES, UNITS

# GT Motorsports palette — one color per driver slot
DRIVER_COLORS = [
    "#7F77DD",  # purple  — driver 1
    "#1D9E75",  # teal    — driver 2
    "#D85A30",  # coral   — driver 3
    "#D4537E",  # pink    — driver 4
]

CONFIG_MARKERS = {
    "baseline": "circle",
    "minus_3":  "diamond",
    "minus_6":  "square",
    "minus_21": "star",
    "acclimation": "triangle-up",
}

STATUS_COLORS = {
    "ok":      "#1D9E75",
    "warn":    "#BA7517",
    "error":   "#E24B4A",
    "missing": "#888780",
}


def _plotly_layout(title: str = "", height: int = 380) -> dict:
    return dict(
        title=dict(text=title, font=dict(size=14, color="#5F5E5A"), x=0, xanchor="left"),
        height=height,
        margin=dict(l=56, r=20, t=40 if title else 20, b=48),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family="sans-serif", size=12, color="#5F5E5A"),
        legend=dict(bgcolor="rgba(0,0,0,0)", borderwidth=0, font=dict(size=11)),
        xaxis=dict(showgrid=True, gridcolor="rgba(128,128,128,0.12)", zeroline=False,
                   linecolor="rgba(128,128,128,0.25)"),
        yaxis=dict(showgrid=True, gridcolor="rgba(128,128,128,0.12)", zeroline=False,
                   linecolor="rgba(128,128,128,0.25)"),
    )


def downsample(df: pd.DataFrame, max_points: int = 4000) -> pd.DataFrame:
    """Thin the dataframe to ~max_points rows for fast rendering."""
    if len(df) <= max_points:
        return df
    step = max(1, len(df) // max_points)
    return df.iloc[::step].copy()


def time_series_chart(
    sessions: list[tuple[pd.DataFrame, dict]],
    channel: str,
    height: int = 350,
    show_legend: bool = True,
) -> go.Figure:
    """
    Overlay one channel across multiple sessions on a single time-series chart.

    Parameters
    ----------
    sessions : list of (df, meta) tuples
    channel  : internal column name, e.g. 'speed_kph'
    """
    display = DISPLAY_NAMES.get(channel, channel)
    unit    = UNITS.get(channel, "")
    fig     = go.Figure()

    for i, (df, meta) in enumerate(sessions):
        if channel not in df.columns:
            continue
        plot_df = downsample(df[["time_s", channel]].dropna())
        color   = DRIVER_COLORS[i % len(DRIVER_COLORS)]
        name    = f"{meta['driver']} — {meta['config']}"
        fig.add_trace(go.Scatter(
            x=plot_df["time_s"],
            y=plot_df[channel],
            mode="lines",
            name=name,
            line=dict(color=color, width=1.5),
            hovertemplate=f"<b>{name}</b><br>t=%{{x:.2f}} s<br>{display}=%{{y:.3f}} {unit}<extra></extra>",
        ))

    layout = _plotly_layout(f"{display}", height)
    layout["xaxis"]["title"] = "Time (s)"
    layout["yaxis"]["title"] = f"{display} ({unit})" if unit else display
    if not show_legend:
        layout["showlegend"] = False
    fig.update_layout(**layout)
    return fig


def stats_bar_chart(
    sessions_meta: list[dict],
    channel: str,
    stat: str = "max",
    height: int = 320,
) -> go.Figure:
    """Bar chart comparing a single stat across sessions."""
    display = DISPLAY_NAMES.get(channel, channel)
    unit    = UNITS.get(channel, "")

    labels, values, colors = [], [], []
    for i, meta in enumerate(sessions_meta):
        h = meta.get("health", {}).get(channel, {})
        key = f"actual_{stat}"
        val = h.get(key)
        if val is None:
            continue
        labels.append(f"{meta['driver']}<br>{meta['config']}")
        values.append(val)
        colors.append(DRIVER_COLORS[i % len(DRIVER_COLORS)])

    fig = go.Figure(go.Bar(
        x=labels, y=values,
        marker_color=colors,
        marker_line_width=0,
        hovertemplate=f"{stat} {display}: %{{y:.3f}} {unit}<extra></extra>",
    ))
    layout = _plotly_layout(f"{stat.title()} {display}", height)
    layout["yaxis"]["title"] = f"{unit}" if unit else display
    layout["bargap"] = 0.3
    fig.update_layout(**layout)
    return fig


def setup_delta_chart(
    sessions_meta: list[dict],
    channel: str,
    stat: str = "actual_mean",
    height: int = 340,
) -> go.Figure:
    """
    Line + scatter chart: ride height delta (x) vs sensor stat (y).
    One line per driver.
    """
    display = DISPLAY_NAMES.get(channel, channel)
    unit    = UNITS.get(channel, "")
    fig     = go.Figure()

    # Group by driver
    drivers = {}
    for i, meta in enumerate(sessions_meta):
        rh = meta.get("ride_height_mm")
        val = meta.get("health", {}).get(channel, {}).get(stat)
        if rh is None or val is None:
            continue
        driver = meta["driver"]
        drivers.setdefault(driver, {"rh": [], "val": [], "config": []})
        drivers[driver]["rh"].append(rh)
        drivers[driver]["val"].append(val)
        drivers[driver]["config"].append(meta["config"])

    for j, (driver, data) in enumerate(sorted(drivers.items())):
        # Sort by ride height
        pairs = sorted(zip(data["rh"], data["val"], data["config"]))
        rhs   = [p[0] for p in pairs]
        vals  = [p[1] for p in pairs]
        cfgs  = [p[2] for p in pairs]
        color = DRIVER_COLORS[j % len(DRIVER_COLORS)]

        fig.add_trace(go.Scatter(
            x=rhs, y=vals,
            mode="lines+markers",
            name=driver,
            line=dict(color=color, width=2),
            marker=dict(size=8, color=color),
            text=cfgs,
            hovertemplate=(
                f"<b>{driver}</b><br>Ride height: %{{x}} mm<br>"
                f"{display}: %{{y:.3f}} {unit}<br>Config: %{{text}}<extra></extra>"
            ),
        ))

    layout = _plotly_layout(f"{display} vs Ride Height", height)
    layout["xaxis"]["title"] = "Ride height delta (mm)"
    layout["yaxis"]["title"] = f"{unit}" if unit else display
    layout["xaxis"]["tickvals"] = [0, -3, -6, -21]
    fig.update_layout(**layout)
    return fig


def gg_diagram(
    sessions: list[tuple[pd.DataFrame, dict]],
    height: int = 400,
) -> go.Figure:
    """Classic G-G (traction circle) scatter plot."""
    fig = go.Figure()
    for i, (df, meta) in enumerate(sessions):
        if "imu_lat_g" not in df.columns or "imu_lon_g" not in df.columns:
            continue
        plot_df = downsample(df[["imu_lat_g", "imu_lon_g"]].dropna(), max_points=2000)
        color = DRIVER_COLORS[i % len(DRIVER_COLORS)]
        fig.add_trace(go.Scatter(
            x=plot_df["imu_lat_g"],
            y=plot_df["imu_lon_g"],
            mode="markers",
            name=f"{meta['driver']} — {meta['config']}",
            marker=dict(color=color, size=3, opacity=0.5),
            hovertemplate="Lat: %{x:.2f} G<br>Lon: %{y:.2f} G<extra></extra>",
        ))

    # Unit circle reference
    theta = np.linspace(0, 2 * np.pi, 200)
    fig.add_trace(go.Scatter(
        x=np.cos(theta), y=np.sin(theta),
        mode="lines",
        line=dict(color="rgba(128,128,128,0.3)", width=1, dash="dot"),
        showlegend=False,
        hoverinfo="skip",
    ))

    layout = _plotly_layout("G-G diagram (traction circle)", height)
    layout["xaxis"]["title"] = "Lateral G"
    layout["yaxis"]["title"] = "Longitudinal G"
    layout["yaxis"]["scaleanchor"] = "x"
    fig.update_layout(**layout)
    return fig


def damper_histogram(
    sessions: list[tuple[pd.DataFrame, dict]],
    corner: str = "damper_fl_pct",
    height: int = 300,
) -> go.Figure:
    """Damper position distribution histogram."""
    display = DISPLAY_NAMES.get(corner, corner)
    fig = go.Figure()
    for i, (df, meta) in enumerate(sessions):
        if corner not in df.columns:
            continue
        series = df[corner].dropna()
        color = DRIVER_COLORS[i % len(DRIVER_COLORS)]
        fig.add_trace(go.Histogram(
            x=series,
            name=f"{meta['driver']} — {meta['config']}",
            marker_color=color,
            opacity=0.7,
            nbinsx=60,
            hovertemplate="Position: %{x:.1f}%<br>Count: %{y}<extra></extra>",
        ))

    layout = _plotly_layout(f"{display} distribution", height)
    layout["xaxis"]["title"] = "Position (%)"
    layout["yaxis"]["title"] = "Sample count"
    layout["barmode"] = "overlay"
    fig.update_layout(**layout)
    return fig
