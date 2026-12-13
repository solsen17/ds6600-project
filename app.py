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

app.layout = html.Div([dash.page_container])

# Run the dashboard
if __name__=='__main__':
    app.run(debug = True, host = '0.0.0.0', port = '8050') # remove to run on Render
    # app.run(debug = True)