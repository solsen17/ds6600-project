from functools import lru_cache

import os
import dotenv

import numpy as np
import pandas as pd
from sqlalchemy import create_engine, text

import plotly.graph_objects as go
from dash import html
import dash_bootstrap_components as dbc

from scipy.stats import gaussian_kde

dotenv.load_dotenv() # not required for use on Render

# NEON Database Environment Variables
NEON_DATABASE_URL_POOLED = os.getenv('NEON_DATABASE_URL_POOLED')
if NEON_DATABASE_URL_POOLED is None:
    raise RuntimeError("NEON_DATABASE_URL_POOLED is not set")
NEON_DATABASE_URL_POOLED = NEON_DATABASE_URL_POOLED.replace('postgresql://', 'postgresql+psycopg://')
engine = create_engine(NEON_DATABASE_URL_POOLED, pool_pre_ping=True)

# Shared Pages Environment Variables
TYPE_LABELS = {"im": "IRONMAN", "im703": "IRONMAN 70.3"}
CUTOFF_SEC = {"IRONMAN": 17 * 3600, "IRONMAN 70.3": int(8.5 * 3600)}  # standard course cutoffs
LEGS = {"swim_sec": "swim", "bike_sec": "bike", "run_sec": "run"}

# ---------- Helpers ----------

# Build a function for safe querying with user inputs.
def query(sql, params=None):
    """Run a SELECT and return a DataFrame. Use :name placeholders for values."""
    with engine.connect() as conn:
        return pd.read_sql_query(text(sql), con=conn, params=params)

def load_events():
    """All events for the dropdowns, with readable type names."""
    events = query("""
        SELECT event_id, event_name, event_type, event_year
        FROM events
        ORDER BY event_year DESC, event_name
    """)
    events["event_type"] = events["event_type"].replace(TYPE_LABELS)
    return events

def year_options(events, event_type):
    """Dropdown options: the years that have races of this type."""
    years = sorted(events.loc[events["event_type"] == event_type, "event_year"].unique(),
                   reverse=True)
    return [{"label": str(y), "value": int(y)} for y in years]

def event_options(events, event_type, year):
    """Dropdown options: the races of this type in this year."""
    subset = events[(events["event_type"] == event_type) &
                    (events["event_year"] == year)].sort_values("event_name")
    return [{"label": name, "value": eid}
            for name, eid in zip(subset["event_name"], subset["event_id"])]

def fmt_time(sec):
    """45305 -> '12:35:05'"""
    h, rem = divmod(int(round(sec)), 3600)
    m, s = divmod(rem, 60)
    return f"{h}:{m:02d}:{s:02d}"


def as_clock(sec):
    """Seconds -> timestamp, so Plotly can label the x-axis as h:mm.
    Rounded to whole seconds (Plotly can't use the extra nanoseconds)."""
    return pd.to_datetime(np.round(sec), unit="s")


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


def add_marker(fig, sec, label, color, line_dash, y=1, yanchor="bottom"):
    """Vertical line + label. (The label is added separately because
    add_vline's annotation_text option errors on date axes.)
    y/yanchor place the label; opacity=1 overrides the template's faded shapes."""
    x = as_clock(sec)
    fig.add_vline(x=x, line_color=color, line_dash=line_dash, line_width=2, opacity=1)
    fig.add_annotation(x=x, y=y, yref="paper", text=label, showarrow=False,
                       yanchor=yanchor, font_color=color,
                       bgcolor="rgba(255,255,255,0.85)")

def num(value, fmt="{:.0f}", unit=""):
    """Format a number for the weather pane; a dash if it's missing."""
    return "—" if pd.isna(value) else fmt.format(value) + unit


def stat(label, text):
    """One line in the weather pane."""
    return html.Li([html.Strong(f"{label}: "), text], className="mb-1")


def clock(ts):
    """Local sunrise/sunset timestamp -> '06:25'."""
    return "—" if pd.isna(ts) else ts.strftime("%H:%M")


@lru_cache(maxsize=32)
def get_results(event_id):
    """One query per event; typing a bib afterwards reuses the cached result.
    Treat the returned DataFrame as read-only (it's shared)."""
    df = query("""
        SELECT bib, age_group, overall_sec, finish_status, swim_sec, bike_sec, run_sec
        FROM results
        WHERE event_id = :eid
    """, {"eid": event_id})
    df["bib"] = df["bib"].astype(str).str.removesuffix(".0")  # 388.0 -> '388'
    return df

def split_finishers(results):
    """Finishers with a recorded time, and the number of DNFs."""
    finishers = results[(results["finish_status"] == "FIN") & (results["overall_sec"] > 0)]
    dnf = int((results["finish_status"] == "DNF").sum())
    return finishers, dnf

def cancelled_legs(finishers):
    """Legs with no time for >80% of finishers -> that leg was likely cancelled."""
    return [leg for col, leg in LEGS.items()
            if (finishers[col].fillna(0) == 0).mean() > 0.8]

def density(seconds, grid):
    """Smoothed curve (KDE) of finish times: % of finishers per hour at each grid time."""
    kde = gaussian_kde(seconds)
    return kde(grid) * 3600 * 100

def weather_panel(event_id, show_sun=True):
    """Weather summary for one event, or a message saying why it can't be shown."""
    w = query("""
        SELECT e.location, e.event_date,
               w.temperature_2m_mean, w.temperature_2m_min, w.temperature_2m_max,
               w.apparent_temperature_max, w.relative_humidity_2m_mean,
               w.wind_speed_10m_mean, w.wind_gusts_10m_max,
               w.precipitation_sum, w.precipitation_hours, w.cloud_cover_mean,
               (w.sunrise AT TIME ZONE l.timezone) AS sunrise,
               (w.sunset AT TIME ZONE l.timezone) AS sunset
        FROM events AS e
        LEFT JOIN weather AS w
               ON w.location = e.location
              AND w.event_date = e.event_date
        LEFT JOIN locations AS l
               ON l.location = e.location
        WHERE e.event_id = :eid
    """, {"eid": event_id})

    if w.empty:
        return dbc.Alert("Event not found.", color="secondary", className="p-2 mb-0")
    row = w.iloc[0]
    if pd.isna(row["event_date"]):
        return dbc.Alert("No race date on record, so weather can't be matched.",
                         color="secondary", className="p-2 mb-0")
    if pd.isna(row["location"]):
        return dbc.Alert("No race location on record, so weather can't be matched.",
                         color="secondary", className="p-2 mb-0")
    if pd.isna(row["temperature_2m_mean"]):
        return dbc.Alert(f"No weather record for {row['location']} on {row['event_date']}.",
                         color="secondary", className="p-2 mb-0")

    stats = [
        stat("Temp", f"{num(row['temperature_2m_mean'], unit='°F')} "
                     f"(low {num(row['temperature_2m_min'], unit='°')}, "
                     f"high {num(row['temperature_2m_max'], unit='°')})"),
        stat("Feels like (max)", num(row["apparent_temperature_max"], unit="°F")),
        stat("Humidity", num(row["relative_humidity_2m_mean"], unit="%")),
    ]
    if show_sun:
        stats += [stat("Sunrise", clock(row["sunrise"])),
                  stat("Sunset", clock(row["sunset"]))]
    stats += [
        stat("Wind", f"{num(row['wind_speed_10m_mean'], unit=' mph')} avg, "
                     f"gusts to {num(row['wind_gusts_10m_max'], unit=' mph')}"),
        stat("Precipitation", f"{num(row['precipitation_sum'], fmt='{:.2f}', unit=' in')} "
                              f"over {num(row['precipitation_hours'], unit=' h')}"),
        stat("Cloud cover", num(row["cloud_cover_mean"], unit="%")),
    ]

    return html.Div([
        html.Div(f"{row['location']} · {row['event_date']}", className="text-muted small mb-2"),
        html.Ul(stats, className="list-unstyled mb-0"),
    ])

def find_bib(results, bib):
    """Look up a bib in one race's results.
    Returns (athlete row, None) if they finished, otherwise (None, message)."""
    if bib is None or not str(bib).strip():
        return None, ""
    bib = str(bib).strip()

    mine = results[results["bib"] == bib]
    if mine.empty:
        return None, dbc.Alert(f"No athlete with bib {bib} in this race.",
                               color="warning", className="p-2 mb-0")

    me = mine.iloc[0]
    if me["finish_status"] != "FIN" or not me["overall_sec"] > 0:
        status = me["finish_status"] if pd.notna(me["finish_status"]) else "without a finish time"
        return None, dbc.Alert(f"Bib {bib} is listed as {status}, so there's no finish time to plot.",
                               color="info", className="p-2 mb-0")
    return me, None


def place_and_percentile(finishers, sec):
    """Place among finishers, and the % of finishers who were slower."""
    place = int((finishers["overall_sec"] < sec).sum()) + 1
    pct = (finishers["overall_sec"] > sec).mean() * 100
    return place, pct

def time_at_percentile(finishers, pct):
    """Finish time that would be faster than pct% of these finishers."""
    return finishers["overall_sec"].quantile(1 - pct / 100)