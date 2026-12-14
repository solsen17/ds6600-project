import pandas as pd

import dash
import dash_bootstrap_components as dbc
from dash import html, dcc, callback, Input, Output, State
import plotly.express as px

from apphelp import (query, get_results, TYPE_LABELS, CUTOFF_SEC,
                     fmt_time, as_clock, empty_figure, add_marker,
                     num, stat, clock)

dash.register_page(__name__, path="/race", name="View a Race")

# ---------- Data loaded once at startup (for the dropdowns) ----------
events = query("""
    SELECT event_id, event_name, event_type, event_year
    FROM events
    ORDER BY event_year DESC, event_name
""")
events["event_type"] = events["event_type"].replace(TYPE_LABELS)


# ---------- Layout ----------
layout = dbc.Container([
    dcc.Store(id="race-last-event"),
    dbc.Row([
        dbc.Col([
            dcc.Link("← Home", href="/"),
            html.H2("View a Race", className="mt-2"),
        ], md=8),
        dbc.Col(
            dbc.Card(dbc.CardBody([
                html.H6("Find me!", className="card-title"),
                dbc.Input(id="race-bib", type="text", placeholder="Bib #", debounce=True),
                html.Div(id="race-bib-msg", className="small mt-2"),
            ])),
            md=4, lg=3, className="ms-auto",
        ),
    ], className="mt-3 mb-3 align-items-start"),

    dbc.Row([
        dbc.Col(dcc.Dropdown(id="race-type-dd",
                             options=sorted(events["event_type"].dropna().unique()),
                             placeholder="1. Race type"), md=3),
        dbc.Col(dcc.Dropdown(id="race-year-dd", placeholder="2. Year", disabled=True), md=2),
        dbc.Col(dcc.Dropdown(id="race-event-dd", placeholder="3. Event", disabled=True), md=7),
    ], className="g-2 mb-4"),

    dbc.Row([
        dbc.Col(
            dcc.Loading(dcc.Graph(id="race-hist",
                                  figure=empty_figure("Pick a race type, year, and event above."))),
            md=9,
        ),
        dbc.Col(
            dbc.Card([
                dbc.CardHeader("Weather"),
                dbc.CardBody(dcc.Loading(html.Div(id="race-weather",
                                                  children="Weather appears once you pick an event."))),
            ]),
            md=3,
        ),
    ]),
], fluid=True)


# ---------- Progressive dropdowns ----------
@callback(
    Output("race-year-dd", "options"),
    Output("race-year-dd", "value"),
    Output("race-year-dd", "disabled"),
    Input("race-type-dd", "value"),
)
def update_years(event_type):
    if event_type is None:
        return [], None, True
    years = sorted(events.loc[events["event_type"] == event_type, "event_year"].unique(),
                   reverse=True)
    return [{"label": str(y), "value": int(y)} for y in years], None, False


@callback(
    Output("race-event-dd", "options"),
    Output("race-event-dd", "value"),
    Output("race-event-dd", "disabled"),
    Input("race-type-dd", "value"),
    Input("race-year-dd", "value"),
)
def update_events(event_type, year):
    if event_type is None or year is None:
        return [], None, True
    subset = events[(events["event_type"] == event_type) &
                    (events["event_year"] == year)].sort_values("event_name")
    options = [{"label": name, "value": eid}
               for name, eid in zip(subset["event_name"], subset["event_id"])]
    return options, None, False


# ---------- Clear the bib when switching races ----------
@callback(
    Output("race-bib", "value"),
    Output("race-last-event", "data"),
    Input("race-event-dd", "value"),
    State("race-last-event", "data"),
)
def clear_bib_on_race_change(event_id, last_event):
    if last_event is not None and event_id != last_event:
        return None, event_id            # switched away from a race: clear the bib
    return dash.no_update, event_id      # first pick: keep whatever was typed


# ---------- Histogram + Find me ----------
@callback(
    Output("race-hist", "figure"),
    Output("race-bib-msg", "children"),
    Input("race-event-dd", "value"),
    Input("race-bib", "value"),
)
def update_histogram(event_id, bib):
    if event_id is None:
        return empty_figure("Pick a race type, year, and event above."), ""

    results = get_results(event_id)
    finishers = results[(results["finish_status"] == "FIN") & (results["overall_sec"] > 0)]
    if finishers.empty:
        return empty_figure("No finish times are recorded for this race."), ""
    dnf = (results["finish_status"] == "DNF").sum()

    event = events.loc[events["event_id"] == event_id].iloc[0]

    fig = px.histogram(x=as_clock(finishers["overall_sec"]), template="simple_white")
    fig.update_traces(
        xbins=dict(size=15 * 60 * 1000),   # 15-minute bins (a date axis counts in milliseconds)
        hovertemplate="Finish time: %{x}<br>Finishers: %{y}<extra></extra>",
    )
    fig.update_xaxes(title="Finish time (h:mm)", tickformat="%H:%M", hoverformat="%H:%M")
    fig.update_yaxes(title="Number of finishers")
    fig.update_layout(title=f"{event['event_name']}: {len(finishers):,} finishers, {dnf:,} DNF",
                      bargap=0.05, margin=dict(t=70))

    cutoff = CUTOFF_SEC.get(event["event_type"])
    if cutoff:
        add_marker(fig, cutoff, "Standard Cutoff", "gray", "dash")
        fig.update_xaxes(range=[as_clock(finishers["overall_sec"].min() - 900),
                                as_clock(max(cutoff, finishers["overall_sec"].max()) + 900)])

    # --- Find me ---
    if bib is None or not str(bib).strip():
        return fig, ""
    bib = str(bib).strip()

    mine = results[results["bib"] == bib]
    if mine.empty:
        return fig, dbc.Alert(f"No athlete with bib {bib} in this race.",
                              color="warning", className="p-2 mb-0")

    me = mine.iloc[0]
    if me["finish_status"] != "FIN" or not me["overall_sec"] > 0:
        status = me["finish_status"] if pd.notna(me["finish_status"]) else "without a finish time"
        return fig, dbc.Alert(f"Bib {bib} is listed as {status}, so there's no finish time to plot.",
                              color="info", className="p-2 mb-0")

    place = int((finishers["overall_sec"] < me["overall_sec"]).sum()) + 1
    add_marker(fig, me["overall_sec"], f"You: {fmt_time(me['overall_sec'])}", "crimson", "solid")
    msg = html.Div([
        html.Strong(fmt_time(me["overall_sec"])),
        f" — {place:,} of {len(finishers):,} finishers",
        html.Br(),
        f"Age group: {me['age_group']}",
    ])
    return fig, msg


# ---------- Weather pane ----------
@callback(Output("race-weather", "children"), Input("race-event-dd", "value"))
def update_weather(event_id):
    if event_id is None:
        return "Weather appears once you pick an event."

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

    return html.Div([
        html.Div(f"{row['location']} · {row['event_date']}", className="text-muted small mb-2"),
        html.Ul([
            stat("Temp", f"{num(row['temperature_2m_mean'], unit='°F')} "
                         f"(low {num(row['temperature_2m_min'], unit='°')}, "
                         f"high {num(row['temperature_2m_max'], unit='°')})"),
            stat("Feels like (max)", num(row["apparent_temperature_max"], unit="°F")),
            stat("Humidity", num(row["relative_humidity_2m_mean"], unit="%")),
            stat("Sunrise", clock(row["sunrise"])),
            stat("Sunset", clock(row["sunset"])),
            stat("Wind", f"{num(row['wind_speed_10m_mean'], unit=' mph')} avg, "
                         f"gusts to {num(row['wind_gusts_10m_max'], unit=' mph')}"),
            stat("Precipitation", f"{num(row['precipitation_sum'], fmt='{:.2f}', unit=' in')} "
                                  f"over {num(row['precipitation_hours'], unit=' h')}"),
            stat("Cloud cover", num(row["cloud_cover_mean"], unit="%")),
        ], className="list-unstyled mb-0"),
    ])
