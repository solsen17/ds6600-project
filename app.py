import dash
from dash import Dash, html
import dash_bootstrap_components as dbc

# Connect to the deployed NEON DB completed in apphelp.py

# Add a custom style sheet to control how the dashboard looks
external_stylesheets = [dbc.themes.JOURNAL]

# Define the Dash app as a Python variable
app = Dash(__name__, use_pages=True, external_stylesheets=external_stylesheets,
           suppress_callback_exceptions=True)
server = app.server

import dash
from dash import Dash, html
import dash_bootstrap_components as dbc

...

app.layout = html.Div([
    dash.page_container,
    html.Footer(dbc.Container([
        html.Hr(),
        html.Small([
            "Data: IRONMAN race results (SOURCE), race locations (SOURCE), "
            "weather from ", html.A("Open-Meteo", href="https://open-meteo.com/", target="_blank"),
            " (CC BY 4.0). ",
            html.A("Code on GitHub", href="YOUR_REPO_URL", target="_blank"), ". ",
            html.Br(),
            "Hosted on free tiers: after a period of inactivity, the first load can take up to "
            "a minute while the app and database wake up.",
        ], className="text-muted"),
    ], fluid=True), className="mt-4 mb-3"),
])

# Run the dashboard
if __name__=='__main__':
    app.run(debug = True, host = '0.0.0.0', port = '8050') # remove to run on Render
    # app.run(debug = True)