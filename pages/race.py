import dash
import dash_bootstrap_components as dbc
from dash import html, dcc, callback, Input, Output, State
import plotly.express as px

from apphelp import (load_events, year_options, event_options,
                     get_results, split_finishers, find_bib, place_and_percentile,
                     CUTOFF_SEC, fmt_time, as_clock, empty_figure, add_marker,
                     weather_panel, cancelled_legs)

dash.register_page(__name__, path="/race", name="View a Race")

# ---------- Data loaded once at startup (for the dropdowns) ----------
events = load_events()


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
    return year_options(events, event_type), None, False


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
    return event_options(events, event_type, year), None, False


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
    finishers, dnf = split_finishers(results)
    if finishers.empty:
        return empty_figure("No finish times are recorded for this race."), ""
    legs = cancelled_legs(finishers)
    note = f" ({', '.join(legs)} cancelled)" if legs else ""

    event = events.loc[events["event_id"] == event_id].iloc[0]

    fig = px.histogram(x=as_clock(finishers["overall_sec"]), template="simple_white")
    fig.update_traces(
        xbins=dict(size=15 * 60 * 1000),   # 15-minute bins (a date axis counts in milliseconds)
        hovertemplate="Finish time: %{x}<br>Finishers: %{y}<extra></extra>",
    )
    fig.update_xaxes(title="Finish time (h:mm)", tickformat="%H:%M", hoverformat="%H:%M")
    fig.update_yaxes(title="Number of finishers")
    fig.update_layout(title=f"{event['event_name']}: {len(finishers):,} finishers, {dnf:,} DNF{note}",
                      bargap=0.05, margin=dict(t=70))

    cutoff = CUTOFF_SEC.get(event["event_type"])
    if cutoff:
        add_marker(fig, cutoff, "Standard Cutoff", "gray", "dash")
        fig.update_xaxes(range=[as_clock(finishers["overall_sec"].min() - 900),
                                as_clock(max(cutoff, finishers["overall_sec"].max()) + 900)])

    # --- Find me ---
    me, msg = find_bib(results, bib)
    if me is None:
        return fig, msg

    sec = me["overall_sec"]
    place, pct = place_and_percentile(finishers, sec)
    add_marker(fig, sec, f"You: {fmt_time(sec)}", "crimson", "solid")
    msg = html.Div([
        html.Strong(fmt_time(sec)),
        f" — {place:,} of {len(finishers):,} finishers",
        html.Br(),
        f"Faster than {pct:.1f}% of finishers",
        html.Br(),
        f"Age group: {me['age_group']}",
    ])
    return fig, msg


# ---------- Weather pane ----------
@callback(Output("race-weather", "children"), Input("race-event-dd", "value"))
def update_weather(event_id):
    if event_id is None:
        return "Weather appears once you pick an event."
    return weather_panel(event_id)