import re
import numpy as np
import dash
import dash_bootstrap_components as dbc
import plotly.graph_objects as go
from dash import html, dcc, callback, Input, Output, State

from apphelp import (load_events, year_options, event_options, empty_figure,
                     as_clock, fmt_time, add_marker, TYPE_CODES, EXCLUDED_EVENTS,
                     get_results, split_finishers, find_bib, place_and_percentile,
                     cancelled_legs, get_pool_counts, pool_curve, pool_percentile)

dash.register_page(__name__, path="/how-fast", name="My mom thinks I'm fast")

# ---------- Data loaded once at startup (for the dropdowns) ----------
events = load_events()
GENDER_WORDS = {"M": "men", "F": "women"}


# ---------- Layout ----------
layout = dbc.Container([
    dcc.Store(id="fast-last-event"),

    dbc.Row(dbc.Col([
        dcc.Link("← Home", href="/"),
        html.H2("My mom thinks I'm fast", className="mt-2"),
    ]), className="mt-3 mb-3"),

    dbc.Row([
        dbc.Col(dcc.Dropdown(id="fast-type-dd",
                             options=sorted(events["event_type"].dropna().unique()),
                             placeholder="1. Race type"), md=2),
        dbc.Col(dcc.Dropdown(id="fast-year-dd", placeholder="2. My year", disabled=True), md=2),
        dbc.Col(dcc.Dropdown(id="fast-event-dd", placeholder="3. My race", disabled=True), md=5),
        dbc.Col(dbc.Input(id="fast-bib", type="text", placeholder="4. My bib #", debounce=True), md=3),
    ], className="g-2 mb-3"),

    dbc.Row([
        dbc.Col(dbc.RadioItems(
            id="fast-compare",
            options=[{"label": "All finishers", "value": "all"},
                     {"label": "My gender", "value": "gender", "disabled": True},
                     {"label": "My age group", "value": "age", "disabled": True}],
            value="all", inline=True,
        ), md=6),
        dbc.Col(html.Div(id="fast-bib-msg", className="small"), md=6),
    ], className="mb-3 align-items-start"),

    dbc.Row(dbc.Col(dcc.Loading(dcc.Graph(
        id="fast-dist", figure=empty_figure("Pick a race type to see the distribution."))))),
], fluid=True)


# ---------- Progressive dropdowns ----------
@callback(
    Output("fast-year-dd", "options"),
    Output("fast-year-dd", "value"),
    Output("fast-year-dd", "disabled"),
    Input("fast-type-dd", "value"),
)
def update_years(event_type):
    if event_type is None:
        return [], None, True
    return year_options(events, event_type), None, False


@callback(
    Output("fast-event-dd", "options"),
    Output("fast-event-dd", "value"),
    Output("fast-event-dd", "disabled"),
    Input("fast-type-dd", "value"),
    Input("fast-year-dd", "value"),
)
def update_events(event_type, year):
    if event_type is None or year is None:
        return [], None, True
    return event_options(events, event_type, year), None, False


# ---------- Clear the bib when switching races ----------
@callback(
    Output("fast-bib", "value"),
    Output("fast-last-event", "data"),
    Input("fast-event-dd", "value"),
    State("fast-last-event", "data"),
)
def clear_bib_on_race_change(event_id, last_event):
    if last_event is not None and event_id != last_event:
        return None, event_id
    return dash.no_update, event_id


# ---------- Distribution plot ----------
# ---------- Distribution plot + Find me ----------
@callback(
    Output("fast-dist", "figure"),
    Output("fast-bib-msg", "children"),
    Output("fast-compare", "options"),
    Output("fast-compare", "value"),
    Input("fast-type-dd", "value"),
    Input("fast-event-dd", "value"),
    Input("fast-bib", "value"),
    Input("fast-compare", "value"),
)
def update_dist(event_type, event_id, bib, compare):
    options = [{"label": "All finishers", "value": "all"},
               {"label": "My gender", "value": "gender", "disabled": True},
               {"label": "My age group", "value": "age", "disabled": True}]
    if event_type is None:
        return empty_figure("Pick a race type to see the distribution."), "", options, "all"

    # --- Find me (optional) ---
    me, msg, race_finishers = None, "", None
    if event_id is not None:
        results = get_results(event_id)
        race_finishers, _ = split_finishers(results)
        me, msg = find_bib(results, bib)

    # --- Which comparisons are available for this athlete ---
    gender = age_group = None
    if me is not None:
        ag = me["age_group"] if isinstance(me["age_group"], str) else ""
        if ag[:1] in GENDER_WORDS:
            gender = ag[0]
            options[1] = {"label": f"My gender ({GENDER_WORDS[gender]})", "value": "gender"}
            if len(ag) > 1:
                age_group = ag
                options[2] = {"label": f"My age group ({ag})", "value": "age"}

    # Fall back to 'all' if the chosen comparison isn't available (no bib, bib cleared, ...)
    if (compare == "gender" and gender is None) or (compare == "age" and age_group is None):
        compare = "all"

    # --- The comparison pool ---
    code = TYPE_CODES[event_type]
    if compare == "gender":
        counts = get_pool_counts(code, gender=gender)
        group = f"All {event_type} {GENDER_WORDS[gender]}"
    elif compare == "age":
        counts = get_pool_counts(code, age_group=age_group)
        group = f"All {event_type} {age_group} finishers"
    else:
        counts = get_pool_counts(code)
        group = f"All {event_type} finishers"
    minutes, curve = pool_curve(counts)
    total = counts["n"].sum()

    fig = go.Figure(go.Scatter(
        x=as_clock(minutes), y=curve, mode="lines",
        line=dict(color="rgb(90,90,90)", width=3),
        fill="tozeroy", fillcolor="rgba(90,90,90,0.15)",
        hovertemplate="%{x|%H:%M}: %{y:.1f}% of finishers per hour<extra></extra>",
    ))

    # --- Me: line, shading for everyone slower, and the message ---
    if me is not None:
        sec = me["overall_sec"]
        pct = pool_percentile(counts, sec)

        right = minutes > sec
        fig.add_trace(go.Scatter(
            x=as_clock(np.concatenate([[sec], minutes[right]])),
            y=np.concatenate([[np.interp(sec, minutes, curve)], curve[right]]),
            mode="lines", line=dict(width=0),
            fill="tozeroy", fillcolor="rgba(220,20,60,0.25)", hoverinfo="skip",
        ))
        add_marker(fig, sec, f"Me: {fmt_time(sec)}", "crimson", "solid")

        place, race_pct = place_and_percentile(race_finishers, sec)
        parts = [
            html.Strong(fmt_time(sec)),
            html.Br(),
            f"Vs. {group[0].lower() + group[1:]} (all years): faster than {pct:.1f}%",
            html.Br(),
            f"In my race: place {place:,} of {len(race_finishers):,} (faster than {race_pct:.1f}%)",
        ]

        # Warn if my own race isn't in the pool (cancelled leg or non-standard event)
        name = events.loc[events["event_id"] == event_id, "event_name"].iloc[0]
        legs = cancelled_legs(race_finishers)
        if legs or re.search(EXCLUDED_EVENTS, name, re.IGNORECASE):
            reason = f"{', '.join(legs)} cancelled" if legs else "non-standard distance"
            parts += [html.Br(),
                      html.Small(f"My race isn't in the comparison pool ({reason}), "
                                 "so this isn't a like-for-like comparison.",
                                 className="text-muted fst-italic")]
        msg = html.Div(parts)

    fig.update_xaxes(title="Finish time (h:mm)", tickformat="%H:%M", hoverformat="%H:%M")
    fig.update_yaxes(title="% of finishers per hour", rangemode="tozero")
    fig.update_layout(template="simple_white", title=f"{group}: {total:,}",
                      showlegend=False, margin=dict(t=70))
    return fig, msg, options, compare