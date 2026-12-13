import os
import dotenv
import pandas as pd
from sqlalchemy import create_engine, text

dotenv.load_dotenv() # not require for use on Render

NEON_DATABASE_URL_UNPOOLED = os.getenv('NEON_DATABASE_URL_UNPOOLED')
if NEON_DATABASE_URL_UNPOOLED is None:
    raise RuntimeError("NEON_DATABASE_URL_UNPOOLED is not set")
NEON_DATABASE_URL_UNPOOLED = NEON_DATABASE_URL_UNPOOLED.replace('postgresql://', 'postgresql+psycopg://')
engine = create_engine(NEON_DATABASE_URL_UNPOOLED, pool_pre_ping=True)

# Build a function for safe querying with user inputs.
def query(sql, params=None):
    """Run a SELECT and return a DataFrame. Use :name placeholders for values."""
    with engine.connect() as conn:
        return pd.read_sql_query(text(sql), con=conn, params=params)
