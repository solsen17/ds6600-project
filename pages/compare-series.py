import dash
from dash import html, dcc

dash.register_page(__name__, path="/compare-series", name="Compare a Series")

layout = html.Div(
    [
        dcc.Link(" <- Home", href="/"),
        html.H2("Compare all Races of a Series (coming soon)")
    ]
)