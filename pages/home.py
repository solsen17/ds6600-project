import dash
from dash import dcc, html
import dash_bootstrap_components as dbc

dash.register_page(__name__, path="/", name="Home")

# Populate the Homepage layout
layout = dbc.Container(
    [
        html.H1('Welcome to the IRONMAN Database (IMDB)', className = "mt-4"),
        html.Hr(),
        dbc.ListGroup(
            [
                dbc.ListGroupItem(
                    [
                        html.H5("View a Race", className = "mb-1"),
                        html.Small("Explore results for an individual race")
                    ], href="/race", action = True
                ),
                dbc.ListGroupItem(
                    [
                        html.H5("Compare Two Races", className = "mb-1"),
                        html.Small("Compare results distributions and weather for two races")
                    ], href="/compare-races", action = True
                ),
                dbc.ListGroupItem(
                    [
                        html.H5("Compare all Races of a Series", className = "mb-1"),
                        html.Small("Compare results distrubutions within a whole event series")
                    ], href="/compare-series", action = True
                ),
                dbc.ListGroupItem(
                    [
                        html.H5("How fast am I really?", className = "mb-1"),
                        html.Small("Compare your finish time against all results in the database")
                    ], href="/how-fast", action = True
                ),
                dbc.ListGroupItem("Research corner: coming soon...", disabled = True)
            ]
        )
    ]
)
