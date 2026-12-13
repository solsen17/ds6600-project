import dash
from dash import html, dcc, callback, Input, Output

from dbhelp import query

dash.register_page(__name__, path="/how-fast", name="How Fast am I Really?")

layout = html.Div(
    [
        dcc.Link(" <- Home", href="/"),
        html.H2("How Fast am I Really?")
    ]
)