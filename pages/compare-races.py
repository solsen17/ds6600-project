import dash
from dash import html, dcc, callback, Input, Output

from dbhelp import query

dash.register_page(__name__, path="/compare-races", name="Compare Two Races")

layout = html.Div(
    [
        dcc.Link(" <- Home", href="/"),
        html.H2("Compare Two Races")
    ]
)