import numpy as np
import plotly.graph_objects as go
import dash
import dash_bootstrap_components as dbc
from dash import html, dcc, callback, Input, Output, State

from apphelp import (load_events, year_options, event_options, empty_figure,
                     get_results, split_finishers, density, as_clock, weather_panel,
                     find_bib, place_and_percentile, add_marker, fmt_time,
                     time_at_percentile, cancelled_legs)

dash.register_page(__name__, path="/compare-races", name="Compare Two Races")

# ---------- Data loaded once at startup (for the dropdowns) ----------
events = load_events()
RACE_COLORS = {1: "rgb(31,119,180)", 2: "rgb(214,39,40)"}         # blue, red
RACE_FILLS  = {1: "rgba(31,119,180,0.15)", 2: "rgba(214,39,40,0.15)"}
LABEL_Y = {1: 0.99, 2: 0.92}   # label heights (fraction of plot height) for bib 1 and bib 2
PROJ_Y = {1: 0.85, 2: 0.78}    # label heights for each bib's projection onto the other race

# ---------- Layout ----------
layout = dbc.Container([
    dcc.Store(id="cmp-last-event-1"),
    dcc.Store(id="cmp-last-event-2"),

        # Title + Find me
    dbc.Row([
        dbc.Col([
            dcc.Link("← Home", href="/"),
            html.H2("Compare Two Races", className="mt-2"),
        ], md=5, lg=6),
        dbc.Col(
            dbc.Card(dbc.CardBody([
                html.H6("Find me!", className="card-title"),
                dbc.Row([
                    dbc.Col([
                        html.Small("Race 1", className="fw-bold", style={"color": RACE_COLORS[1]}),
                        dbc.Input(id="cmp-bib-1", type="text", placeholder="Bib #", debounce=True),
                        html.Div(id="cmp-bib-1-msg", className="small mt-1"),
                    ], md=6),
                    dbc.Col([
                        html.Small("Race 2", className="fw-bold", style={"color": RACE_COLORS[2]}),
                        dbc.Input(id="cmp-bib-2", type="text", placeholder="Bib #", debounce=True),
                        html.Div(id="cmp-bib-2-msg", className="small mt-1"),
                    ], md=6),
                ], className="g-3"),
            ])),
            md=7, lg=6, className="ms-auto",
        ),
    ], className="mt-3 mb-3 align-items-start"),

    # Type (shared) + Year/Event for each race
    dbc.Row([
        dbc.Col(dcc.Dropdown(id="cmp-type-dd",
                             options=sorted(events["event_type"].dropna().unique()),
                             placeholder="1. Race type"), md=2),
        dbc.Col([
            dbc.Row([
                dbc.Col(html.Strong("Race 1:"), width="auto"),
                dbc.Col(dcc.Dropdown(id="cmp-year-1", placeholder="Year", disabled=True), md=3),
                dbc.Col(dcc.Dropdown(id="cmp-event-1", placeholder="Event", disabled=True)),
            ], className="g-2 mb-2 align-items-center"),
            dbc.Row([
                dbc.Col(html.Strong("Race 2:"), width="auto"),
                dbc.Col(dcc.Dropdown(id="cmp-year-2", placeholder="Year", disabled=True), md=3),
                dbc.Col(dcc.Dropdown(id="cmp-event-2", placeholder="Event", disabled=True)),
            ], className="g-2 align-items-center"),
        ], md=10),
    ], className="g-2 mb-4"),

    # Density plot + two weather sections
    dbc.Row([
        dbc.Col(
            dcc.Loading(dcc.Graph(id="cmp-density",
                                  figure=empty_figure("Pick a race type, then a year and event for each race."))),
            md=8,
        ),
        dbc.Col(
            dbc.Card([
                dbc.CardHeader("Weather"),
                dbc.CardBody([
                    html.H6("Race 1", style={"color": RACE_COLORS[1]}),
                    dcc.Loading(html.Div(id="cmp-weather-1", children="Pick Race 1 to see its weather.")),
                    html.Hr(),
                    html.H6("Race 2", style={"color": RACE_COLORS[2]}),
                    dcc.Loading(html.Div(id="cmp-weather-2", children="Pick Race 2 to see its weather.")),
                ]),
            ]),
            md=4,
        ),
    ]),
], fluid=True)


# ---------- Progressive dropdowns ----------
## Type -> years for BOTH races (and clear both)
@callback(
    Output("cmp-year-1", "options"),
    Output("cmp-year-1", "value"),
    Output("cmp-year-1", "disabled"),
    Output("cmp-year-2", "options"),
    Output("cmp-year-2", "value"),
    Output("cmp-year-2", "disabled"),
    Input("cmp-type-dd", "value"),
)
def update_years(event_type):
    if event_type is None:
        return [], None, True, [], None, True
    options = year_options(events, event_type)
    return options, None, False, options, None, False


## Type + Year 1 -> events for Race 1
@callback(
    Output("cmp-event-1", "options"),
    Output("cmp-event-1", "value"),
    Output("cmp-event-1", "disabled"),
    Input("cmp-type-dd", "value"),
    Input("cmp-year-1", "value"),
)
def update_events_1(event_type, year):
    if event_type is None or year is None:
        return [], None, True
    return event_options(events, event_type, year), None, False


## Type + Year 2 -> events for Race 2
@callback(
    Output("cmp-event-2", "options"),
    Output("cmp-event-2", "value"),
    Output("cmp-event-2", "disabled"),
    Input("cmp-type-dd", "value"),
    Input("cmp-year-2", "value"),
)
def update_events_2(event_type, year):
    if event_type is None or year is None:
        return [], None, True
    return event_options(events, event_type, year), None, False


# ---------- Clear each bib when its race changes ----------
@callback(
    Output("cmp-bib-1", "value"),
    Output("cmp-last-event-1", "data"),
    Input("cmp-event-1", "value"),
    State("cmp-last-event-1", "data"),
)
def clear_bib_1(event_id, last_event):
    if last_event is not None and event_id != last_event:
        return None, event_id
    return dash.no_update, event_id


@callback(
    Output("cmp-bib-2", "value"),
    Output("cmp-last-event-2", "data"),
    Input("cmp-event-2", "value"),
    State("cmp-last-event-2", "data"),
)
def clear_bib_2(event_id, last_event):
    if last_event is not None and event_id != last_event:
        return None, event_id
    return dash.no_update, event_id

# ---------- Density plot + Find me ----------
@callback(
    Output("cmp-density", "figure"),
    Output("cmp-bib-1-msg", "children"),
    Output("cmp-bib-2-msg", "children"),
    Input("cmp-event-1", "value"),
    Input("cmp-event-2", "value"),
    Input("cmp-bib-1", "value"),
    Input("cmp-bib-2", "value"),
)
def update_density(event_1, event_2, bib_1, bib_2):
    chosen = {n: eid for n, eid in {1: event_1, 2: event_2}.items() if eid is not None}
    if not chosen:
        return empty_figure("Pick a race type, then a year and event for each race."), "", ""

    bibs = {1: bib_1, 2: bib_2}
    msgs = {1: "", 2: ""}
    finishers_by_race, athletes, title_lines = {}, {}, []

    for n, eid in chosen.items():
        results = get_results(eid)
        finishers, dnf = split_finishers(results)
        legs = cancelled_legs(finishers)
        note = f" ({', '.join(legs)} cancelled)" if legs else ""
        name = events.loc[events["event_id"] == eid, "event_name"].iloc[0]
        title_lines.append(f"<span style='color:{RACE_COLORS[n]}'><b>Race {n}</b>: {name}: "
                           f"{len(finishers):,} finishers, {dnf:,} DNF{note}</span>")
        if len(finishers) > 1:   # a curve needs at least 2 times
            finishers_by_race[n] = finishers

        me, msgs[n] = find_bib(results, bibs[n])
        if me is not None:
            athletes[n] = me

    if not finishers_by_race:
        return empty_figure("No finish times are recorded for the selected race(s)."), msgs[1], msgs[2]

    # One shared time grid covering both races, with 30 minutes of padding
    lo = min(f["overall_sec"].min() for f in finishers_by_race.values()) - 1800
    hi = max(f["overall_sec"].max() for f in finishers_by_race.values()) + 1800
    grid = np.linspace(lo, hi, 400)

    fig = go.Figure()
    for n, finishers in finishers_by_race.items():
        fig.add_trace(go.Scatter(
            x=as_clock(grid), y=density(finishers["overall_sec"], grid),
            name=f"Race {n}", mode="lines",
            line=dict(color=RACE_COLORS[n], width=3),
            fill="tozeroy", fillcolor=RACE_FILLS[n],
            hovertemplate="%{y:.1f}% of finishers per hour",
        ))

    # --- Find me: each bib on its own race ---
    for n, me in athletes.items():
        if n not in finishers_by_race:
            continue
        finishers = finishers_by_race[n]
        sec = me["overall_sec"]
        place, pct = place_and_percentile(finishers, sec)
        add_marker(fig, sec, f"Bib {n}: {fmt_time(sec)}", RACE_COLORS[n], "solid",
                   y=LABEL_Y[n], yanchor="top")
        parts = [
            html.Strong(fmt_time(sec)),
            f" — {place:,} of {len(finishers):,} finishers",
            html.Br(),
            f"Faster than {pct:.1f}% of finishers",
            html.Br(),
            f"Age group: {me['age_group']}",
        ]

        # --- Projection: the same percentile in the other race ---
        other = 2 if n == 1 else 1
        if other in finishers_by_race:
            other_fin = finishers_by_race[other]
            proj = time_at_percentile(other_fin, pct)
            proj_place, _ = place_and_percentile(other_fin, proj)
            add_marker(fig, proj, f"Bib {n} → Race {other}: ≈{fmt_time(proj)}",
                       RACE_COLORS[other], "dash", y=PROJ_Y[n], yanchor="top")
            parts += [
                html.Br(),
                html.Span(f"≈ {fmt_time(proj)} in Race {other} "
                          f"(about {proj_place:,} of {len(other_fin):,})",
                          style={"color": RACE_COLORS[other]}),
            ]
            if cancelled_legs(finishers) != cancelled_legs(other_fin):
                parts += [
                    html.Br(),
                    html.Small("Courses differ (a leg was cancelled), so this isn't a like-for-like comparison.",
                               className="text-muted fst-italic"),
            ]

        msgs[n] = html.Div(parts)

    fig.update_xaxes(title="Finish time (h:mm)", tickformat="%H:%M", hoverformat="%H:%M")
    fig.update_yaxes(title="% of finishers per hour", rangemode="tozero")
    fig.update_layout(template="simple_white",
                      title=dict(text="<br>".join(title_lines), font_size=14),
                      showlegend=False, hovermode="x unified", margin=dict(t=90))
    return fig, msgs[1], msgs[2]


# ---------- Weather sections ----------
@callback(Output("cmp-weather-1", "children"), Input("cmp-event-1", "value"))
def update_weather_1(event_id):
    if event_id is None:
        return "Pick Race 1 to see its weather."
    return weather_panel(event_id, show_sun=False)


@callback(Output("cmp-weather-2", "children"), Input("cmp-event-2", "value"))
def update_weather_2(event_id):
    if event_id is None:
        return "Pick Race 2 to see its weather."
    return weather_panel(event_id, show_sun=False)