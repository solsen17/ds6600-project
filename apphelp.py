from functools import lru_cache

import os
import dotenv

import pandas as pd
from sqlalchemy import create_engine, text

import plotly.graph_objects as go
from dash import html

dotenv.load_dotenv() # not required for use on Render

# NEON Database Environment Variables
NEON_DATABASE_URL_UNPOOLED = os.getenv('NEON_DATABASE_URL_UNPOOLED')
if NEON_DATABASE_URL_UNPOOLED is None:
    raise RuntimeError("NEON_DATABASE_URL_UNPOOLED is not set")
NEON_DATABASE_URL_UNPOOLED = NEON_DATABASE_URL_UNPOOLED.replace('postgresql://', 'postgresql+psycopg://')
engine = create_engine(NEON_DATABASE_URL_UNPOOLED, pool_pre_ping=True)

# Shared Pages Environment Variables
TYPE_LABELS = {"im": "IRONMAN", "im703": "IRONMAN 70.3"}
CUTOFF_SEC = {"IRONMAN": 17 * 3600, "IRONMAN 70.3": int(8.5 * 3600)}  # standard course cutoffs

# ---------- Helpers ----------

# Build a function for safe querying with user inputs.
def query(sql, params=None):
    """Run a SELECT and return a DataFrame. Use :name placeholders for values."""
    with engine.connect() as conn:
        return pd.read_sql_query(text(sql), con=conn, params=params)

def fmt_time(sec):
    """45305 -> '12:35:05'"""
    h, rem = divmod(int(round(sec)), 3600)
    m, s = divmod(rem, 60)
    return f"{h}:{m:02d}:{s:02d}"


def as_clock(sec):
    """Seconds -> timestamp, so Plotly can label the x-axis as h:mm."""
    return pd.to_datetime(sec, unit="s")


def empty_figure(message):
    """dcc.Graph always needs a figure. This makes a blank one with a message
    in the middle. Axes hidden to prevent chart look."""
    fig = go.Figure()
    fig.add_annotation(text=message, x=0.5, y=0.5, xref="paper", yref="paper",
                       showarrow=False, font_size=16)
    fig.update_xaxes(visible=False)
    fig.update_yaxes(visible=False)
    fig.update_layout(template="simple_white")
    return fig


def add_marker(fig, sec, label, color, line_dash):
    """Vertical line + label at the top. (The label is added separately because
    add_vline's annotation_text option errors on date axes.)"""
    x = as_clock(sec)
    fig.add_vline(x=x, line_color=color, line_dash=line_dash, line_width=2)
    fig.add_annotation(x=x, y=1, yref="paper", text=label, showarrow=False,
                       yanchor="bottom", font_color=color)


def num(value, fmt="{:.0f}", unit=""):
    """Format a number for the weather pane; a dash if it's missing."""
    return "—" if pd.isna(value) else fmt.format(value) + unit


def stat(label, text):
    """One line in the weather pane."""
    return html.Li([html.Strong(f"{label}: "), text], className="mb-1")


def clock(ts):
    """'2019-07-28 06:25:52-04:00' -> '06:25' (local time at the race)."""
    return "—" if pd.isna(ts) else str(ts)[11:16]


@lru_cache(maxsize=32)
def get_results(event_id):
    """One query per event; typing a bib afterwards reuses the cached result.
    Treat the returned DataFrame as read-only (it's shared)."""
    df = query("""
        SELECT bib, age_group, overall_sec, finish_status
        FROM results
        WHERE event_id = :eid
    """, {"eid": event_id})
    df["bib"] = df["bib"].astype(str).str.removesuffix(".0")  # 388.0 -> '388'
    return df


