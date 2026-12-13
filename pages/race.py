import dash
from dash import html, dcc, callback, Input, Output
import dash_bootstrap_components as dbc

from dbhelp import query

dash.register_page(__name__, path="/race", name="View a Race")

# Dropdown Query
events = query(
    sql = """
            SELECT
                event_id,
                event_name,
                event_type,
                event_year
            FROM events
            ORDER BY event_year DESC, event_name
        """
)
event_types = {"im": "IRONMAN",
               "im703": "IRONMAN 70.3"}
events['event_type'] = events.event_type.map(event_types)
dropdown_options = list(event_types.values())

layout = html.Div(
    [
        dcc.Link(" <- Home", href="/"),
        html.H2("View a Race"),
        dcc.Dropdown(
            id = "race-type-dd",
            options = dropdown_options,
            placeholder = "1. Choose a race type"
        ),
        dcc.Dropdown(
            id = "race-year-dd",
            placeholder = "2. Choose a year",
            disabled = True
        ),
        dcc.Dropdown(
            id = "race-event-dd",
            placeholder = "3. Choose an event",
            disabled = True
        ),
        dbc.Spinner(
            html.Div(id="race-output"),
            color="primary",     
            type="border",       
            size="sm",
            delay_show=300
        )
    ]
)

# Callbacks for dynamic filters

## Step 1: Type selected, fill in years for that type
@callback(
    Output(component_id = "race-year-dd", component_property = "options"),
    Output(component_id = "race-year-dd", component_property = "value"),
    Output(component_id = "race-year-dd", component_property = "disabled"),
    Input(component_id = "race-type-dd", component_property = "value")
)
def update_years(event_type):
    if event_type is None:
        return [], None, True
    years = sorted(events.loc[events["event_type"] == event_type, "event_year"].unique(),
                   reverse = True)
    options = [{"label": str(y), "value": int(y)} for y in years]
    return options, None, False

## Step 2: Type and Year selected, fill in events
@callback(
    Output(component_id = "race-event-dd", component_property = "options"),
    Output(component_id = "race-event-dd", component_property = "value"),
    Output(component_id = "race-event-dd", component_property = "disabled"),
    Input(component_id = "race-type-dd", component_property = "value"),
    Input(component_id = "race-year-dd", component_property = "value")
)
def update_events(event_type, year):
    if event_type is None or year is None:
        return [], None, True
    subset = events[(events["event_type"] == event_type) &
                    (events["event_year"] == year)].sort_values("event_name")
    options = [{"label": name, "value": eid} for name, eid in
                zip(subset["event_name"], subset["event_id"])]
    return options, None, False

## Step 3: Event picked, query for the results!
@callback(
    Output(component_id = "race-output", component_property = "children"),
    Input(component_id = "race-event-dd", component_property = "value")
)
def show_race(event_id):
    if event_id is None:
        return "Please pick a race type, year, and event above."
    results = query(
        sql = """
                SELECT *
                FROM results
                WHERE event_id = :eid
        """,
        params={"eid": event_id}
    )
    return f"{len(results)} finishers"