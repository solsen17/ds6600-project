import numpy as np
import pandas as pd
import os

import dotenv # remove for use on Render
from sqlalchemy import create_engine

import plotly.express as px
import plotly.figure_factory as ff

import dash
from dash import dcc, html, Dash
from dash.dependencies import Input, Output
import dash_bootstrap_components as dbc

# Connect to the deployed NEON DB
dotenv.load_dotenv()
NEON_DATABASE_URL_UNPOOLED = os.getenv('NEON_DATABASE_URL_UNPOOLED')
NEON_DATABASE_URL_UNPOOLED = NEON_DATABASE_URL_UNPOOLED.replace('postgresql://', 'postgresql+psycopg://')
engine = create_engine(NEON_DATABASE_URL_UNPOOLED, pool_pre_ping=True)

# Add a custom style sheet to control how the dashboard looks
external_stylesheets = [dbc.themes.JOURNAL]

# Define the Dash app as a Python variable
app = Dash(__name__, use_pages=True, external_stylesheets=external_stylesheets)
server = app.server

# Populate the Dashboard's layout
app.layout = html.Div(
    [
        html.H1('Welcome to IRONMAN Database (IMDB)'),
        dcc.Tabs(
            [
                dcc.Tab(label = 'View a Race'),
                dcc.Tab(label = 'Compare Two Races'),
                dcc.Tab(label = 'Compare a Series'),
                dcc.Tab(label = 'How fast am I really?')
            ]
        )
    ]
)

# Dropdown menus

## Dropdown for the 'View a Race Tab'
myquery = '''
SELECT 
    event_id,
    event_name,
    event_type,
    event_year
FROM events
'''
events_dropdown = pd.read_sql_query(myquery, con=engine)
event_types = {"im": "IRONMAN",
               "im703": "IRONMAN 70.3"}
events_dropdown['event_type'] = events_dropdown.event_type.map(event_types)

# Run the dashboard
if __name__=='__main__':
    app.run(debug = True, host = '0.0.0.0', port = '8050') # remove to run on Render
    # app.run(debug = True)