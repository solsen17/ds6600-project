import dash
from dash import html, dcc, callback, Input, Output

from apphelp import (query, get_results, TYPE_LABELS, CUTOFF_SEC,
                     fmt_time, as_clock, empty_figure, add_marker,
                     num, stat, clock)

dash.register_page(__name__, path="/how-fast", name="How Fast am I Really?")

layout = html.Div(
    [
        dcc.Link(" <- Home", href="/"),
        html.H2("How Fast am I Really?")
    ]
)