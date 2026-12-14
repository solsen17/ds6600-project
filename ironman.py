import numpy as np
import pandas as pd
import re
import unicodedata

import dotenv
import os
import time

import psycopg
from sqlalchemy import create_engine

import openmeteo_requests
import requests_cache
from retry_requests import retry

class ironman:

# ENV variables and database connections
    def __init__(self):
        dotenv.load_dotenv()
        self.POSTGRES_PASSWORD = os.getenv('POSTGRES_PASSWORD')
        self.engine = f'postgresql+psycopg://postgres:{self.POSTGRES_PASSWORD}@localhost:5432/imdb'
        self.db_url = os.getenv('NEON_DATABASE_URL_UNPOOLED')
        self.neon_engine = create_engine(self.db_url.replace('postgresql://', 'postgresql+psycopg://'), pool_pre_ping=True)

        # Schema: primary keys and relationships (used for the DBML docs)
        self.primary_keys = {
            'results': ['bib', 'event_id'],
            'events': ['event_id'],
            'locations': ['location'],
            'weather': ['location', 'event_date'],
        }
        self.refs = [
            "Ref: events.event_id < results.event_id",
            "Ref: events.(location, event_date) > weather.(location, event_date)",
            "Ref: weather.location > locations.location",
            "Ref: locations.location < events.location",
        ]

# Raw data acquisition

## get daily weather for each event location and date (Open-Meteo archive API)
    def get_weather(self, limit=None, sleep_sec=0.5):
        events = pd.read_csv('data/processed/events.csv', dtype={'event_id': str})
        locations = pd.read_csv('data/processed/locations.csv')
        events['event_date'] = pd.to_datetime(events['event_date'])

        # 1. All non-null combinations of event location and date
        weather_requests = pd.merge(events, locations,
                                    on='location',
                                    how='inner',
                                    validate='many_to_one')
        weather_requests = (weather_requests[['location', 'event_date', 'latitude', 'longitude']]
                            .dropna().drop_duplicates(keep='first').reset_index(drop=True))
        if limit is not None:
            weather_requests = weather_requests.head(limit)

        # 2. Open-Meteo client with cache and retry on error
        cache_session = requests_cache.CachedSession('.cache', expire_after=-1)
        retry_session = retry(cache_session, retries=5, backoff_factor=0.2)
        openmeteo = openmeteo_requests.Client(session=retry_session)
        url = "https://archive-api.open-meteo.com/v1/archive"

        daily_cols = ["temperature_2m_mean", "temperature_2m_max", "temperature_2m_min", "apparent_temperature_mean",
                      "apparent_temperature_max", "apparent_temperature_min", "wind_speed_10m_max", "wind_gusts_10m_max",
                      "sunrise", "sunset", "precipitation_sum", "precipitation_hours", "cloud_cover_mean",
                      "relative_humidity_2m_mean", "relative_humidity_2m_max", "relative_humidity_2m_min",
                      "wind_gusts_10m_mean", "wind_speed_10m_mean"]

        weather_frames = []

        for index, row in weather_requests.iterrows():
            event_date = row['event_date'].strftime('%Y-%m-%d')

            params = {
                "latitude": row['latitude'],
                "longitude": row['longitude'],
                "start_date": event_date,
                "end_date": event_date,
                "daily": daily_cols,
                "timezone": "auto",
                "temperature_unit": "fahrenheit",
                "wind_speed_unit": "mph",
                "precipitation_unit": "inch",
            }

            responses = openmeteo.weather_api(url, params=params)
            response = responses[0]
            print(f"Index: {index}, for {row['location']} on {event_date}")

            # Process daily data. The order of variables matches daily_cols.
            daily = response.Daily()
            daily_data = {}
            for i, col in enumerate(daily_cols):
                if col in ("sunrise", "sunset"):
                    daily_data[col] = pd.to_datetime(daily.Variables(i).ValuesInt64AsNumpy(),
                                                     unit="s", utc=True)
                else:
                    daily_data[col] = daily.Variables(i).ValuesAsNumpy()

            daily_dataframe = pd.DataFrame(data=daily_data)
            daily_dataframe['location'] = row['location']
            daily_dataframe['event_date'] = row['event_date']
            daily_dataframe['timezone'] = response.Timezone().decode()

            weather_frames.append(daily_dataframe)
            time.sleep(sleep_sec)

        weather = pd.concat(weather_frames, ignore_index=True)
        weather.to_parquet('data/raw/weather.parquet', index=False)
        return weather
    
# Organize raw data into processed (3NF) data

## results: one row per athlete per event
    def make_results(self):
        results = pd.read_csv('data/raw/ironman_dataset_deidentified_v4.csv',
                              dtype={'event_id': str})
        n = len(results)
        results = results.drop_duplicates()
        print(f"{n - len(results)} full duplicates dropped.")

        time_cols = ['swim_sec', 't1_sec', 'bike_sec', 't2_sec', 'run_sec', 'overall_sec', 'finish_status']
        n = len(results)
        results = results.dropna(subset=time_cols, how='all')
        print(f"{n - len(results)} rows with no time values dropped.")

        results['bib'] = results['bib'].fillna(99999.0).astype('Int64')
        n = len(results)
        results = results.drop_duplicates(subset=['bib', 'event_id'], keep='first')
        print(f"{n - len(results)} duplicates on bib + event dropped.")

        results = results.drop(['event_name', 'race_type', 'race_year',
                                'country_iso2', 'total_distance_km', 'source'], axis=1)
        results.to_csv('data/processed/results.csv', index=False)

## name helpers for matching events to the locations data
    def normalize_race_name(self, name):
        n = name.lower() # convert to lowercase
        n = re.sub(r"\b(19|20)\d{2}\b", "", n)  # remove year only, not '5150'
        n = re.sub(r"ironman\s*", "", n) # remove 'ironman'
        n = re.sub(r"70\.3\s*", "", n) # remove '70.3
        n = re.sub(r":\s*triathlon", "", n) # remove "triathlon"
        n = re.sub(r"\s+", " ", n).strip() # remove extra space
        n = re.sub(r"\([^)]*\)", " ", n) # Remove parenthetical content
        return n.strip().replace(' ', '-') # return with dashes

    def match_key(self, name):
        """normalize_race_name + strip accents + drop every non-letter/digit"""
        if pd.isna(name):
            return np.nan
        name = unicodedata.normalize('NFKD', str(name)).encode('ascii', 'ignore').decode()
        return re.sub(r'[^a-z0-9]', '', self.normalize_race_name(name))

## events and locations: built together from one 3-stage join
    def make_events_locations(self):
        # ---------- Load the two raw event sources ----------
        subevents = pd.read_csv('data/raw/all_subevents.csv')
        race_metadata = pd.read_csv('data/raw/race_metadata.csv')
        race_metadata.race_id = race_metadata.race_id.astype(str)

        subevents = subevents.rename(columns={
            'subevent_name': 'event_name',
            'subevent_id': 'event_id',
            'subevent_date': 'event_date',
            'year': 'event_year'})
        subevents['event_date'] = pd.to_datetime(subevents['event_date'], format="%m/%d/%Y")
        subevents = subevents.drop('reconstructed', axis=1)

        race_metadata = race_metadata.rename(columns={
            'race_name': 'event_name',
            'race_id': 'event_id',
            'race_type': 'event_type',
            'race_date': 'event_date',
            'race_year': 'event_year'})
        # race_date in the raw file is one day early; rebuild it from the UTC timestamp
        race_metadata['event_date_original'] = pd.to_datetime(race_metadata['event_date'], format="%Y-%m-%d")
        race_metadata['event_date'] = pd.to_datetime(race_metadata['unix_timestamp'], unit='s').dt.normalize()
        race_metadata = race_metadata.drop('unix_timestamp', axis=1)

        events = pd.concat([subevents, race_metadata], axis=0, ignore_index=True)

        # Filter to events that appear in the processed results
        result_ids = pd.read_csv('data/processed/results.csv', usecols=['event_id'],
                                 dtype={'event_id': str})['event_id']
        events = events[events['event_id'].isin(result_ids)]

        # ---------- Prep events and locations for joining ----------
        new_locations = pd.read_excel("data/raw/Historical Ironman Race Locations (1978–2026).xlsx")

        events['event_type'] = events['event_type'].fillna(events['parent_slug'].str.split("-").str[0])
        events['event_type'] = events['event_type'].replace({'him': 'im703'})
        events['norm_name'] = events['parent_slug'].str.split('-').str[1:].str.join('-')
        events['norm_name'] = events['norm_name'].fillna(events['event_name'].map(self.normalize_race_name))
        events['key_slug'] = events['norm_name'].map(self.match_key)
        events['key_name'] = events['event_name'].map(self.match_key)

        parent_slug = new_locations['Edition ID'].str.extract(r'^(.*?)(?:-\d{4}(?:-|$))')[0]
        new_locations['norm_name'] = parent_slug.str.split('-').str[1:].str.join('-')
        new_locations['event_type'] = parent_slug.str.split('-').str.get(0)
        new_locations['event_year'] = new_locations['Season']
        new_locations = new_locations.rename(columns={'Race date': 'event_date'})
        new_locations = new_locations[new_locations['Point role'] == 'Host city']
        new_locations['key_slug'] = new_locations['norm_name'].map(self.match_key)
        new_locations['key_race'] = new_locations['Race'].map(self.match_key)

        # Manual fix -- AI error: Puerto Rico 70.3 editions geocoded to San Juan, Argentina.
        # Through 2019 the only 'San Juan' 70.3 was Puerto Rico; from 2022 both exist and Race says which.
        pr = (new_locations['key_slug'].eq('sanjuan')
              & new_locations['event_type'].eq('im703')
              & (new_locations['key_race'].str.contains('puertorico') | new_locations['event_year'].le(2019)))
        new_locations.loc[pr, ['Host location', 'Latitude', 'Longitude']] = ['San Juan, Puerto Rico', 18.46633, -66.10572]

        # ---------- 3-stage join ----------
        # Stage 1: event slug -> location slug
        step_1 = events.copy()
        m = pd.merge(step_1, new_locations,
                     left_on=['event_type', 'event_year', 'key_slug'],
                     right_on=['event_type', 'event_year', 'key_slug'],
                     how='left', indicator='matched')
        # several editions with the same name in one year (split World Champs, Arizona 2008): closest date wins
        m['date_gap'] = (m['event_date_x'] - m['event_date_y']).dt.days.abs()
        m = m.sort_values('date_gap').drop_duplicates('event_id')
        ids = m[m['matched'] != 'both'].event_id

        # Stage 2: event name -> location race name
        step_2 = events[events['event_id'].isin(ids)]
        m2 = pd.merge(step_2, new_locations,
                      left_on=['event_type', 'event_year', 'key_name'],
                      right_on=['event_type', 'event_year', 'key_race'],
                      how='left', indicator='matched')
        m2['date_gap'] = (m2['event_date_x'] - m2['event_date_y']).dt.days.abs()
        m2 = m2.sort_values('date_gap').drop_duplicates('event_id')
        ids2 = m2[m2['matched'] != 'both'].event_id

        # Stage 3: event name -> location slug
        step_3 = events[events['event_id'].isin(ids2)]
        m3 = pd.merge(step_3, new_locations,
                      left_on=['event_type', 'event_year', 'key_name'],
                      right_on=['event_type', 'event_year', 'key_slug'],
                      how='left', indicator='matched')
        m3['date_gap'] = (m3['event_date_x'] - m3['event_date_y']).dt.days.abs()
        m3 = m3.sort_values('date_gap').drop_duplicates('event_id')

        # ---------- Combine the stages ----------
        m = m[m.matched == 'both']     # keep only rows matched in stage 1
        m2 = m2[m2.matched == 'both']  # keep only rows matched in stage 2
        dfs = [m, m2, m3]              # stage 3 keeps all remaining rows
        shared_cols = list(set.intersection(*(set(df.columns) for df in dfs)))
        m1 = m[shared_cols]
        m2 = m2[shared_cols]
        m3 = m3[shared_cols]
        combo = pd.concat([m1, m2, m3], ignore_index=True)

        # keep the og dataset dates first, fill with AI stuff
        combo['event_date'] = combo['event_date_x'].fillna(combo['event_date_y'])
        keeper_cols = ['Race', 'event_name', 'Host location', 'Latitude', 'Longitude',
                       'event_date', 'event_id', 'event_year', 'Edition ID', 'event_type']
        combo_final = combo[keeper_cols]

        # ---------- Manual matches the join missed ----------
        pairs = {
            '2022 IRONMAN World Championship Thursday': 'im-world-championship-2022-2022-10-06',
            '2023 IRONMAN World Championship - Women': 'im-world-championship-2023-2023-10-14',
            '2024 IRONMAN World Championship - Women': 'im-world-championship-2024-2024-09-22',
            '2025 IRONMAN World Championship - Women': 'im-world-championship-2025-2025-10-11',
            'Ironman Italy 2021': 'im-italy-emilia-romagna-2021',
            "Ironman 70.3 Virginia's Blue Ridge 2021": "im703-virginia-2021",
            "Ironman 70.3 Virginia's Blue Ridge 2019": "im703-virginia-2019"
        }
        # 1. Automatically find all columns present in both DataFrames
        cols_to_fill = combo_final.columns.intersection(new_locations.columns).drop('Edition ID', errors='ignore')
        # 2. Map 'event_name' to 'Edition ID'
        mapped_slugs = combo_final['event_name'].map(pairs)
        # 3. Align new_locations to match combo_final's exact rows
        aligned_locations = (
            new_locations
            [new_locations['Edition ID'].isin(pairs.values())]  # only the 7 target rows
            .drop_duplicates(subset='Edition ID')                # one row per slug, needed for reindex
            .set_index('Edition ID')                             # look up rows by slug
            .reindex(mapped_slugs)                               # put them in combo_final's row order
            .set_axis(combo_final.index)                         # align row labels for fillna
        )
        # 4. Fill only the NaNs across all matching columns
        combo_final[cols_to_fill] = combo_final[cols_to_fill].fillna(aligned_locations[cols_to_fill])

        combo_final = combo_final.drop('Edition ID', axis=1)
        combo_final = combo_final.rename(columns={'Race': 'series',
                                                  'Host location': 'location',
                                                  'Latitude': 'latitude',
                                                  'Longitude': 'longitude'})
        # Standardize 'location' to the most frequent spelling per (latitude, longitude)
        combo_final['location'] = combo_final.groupby(['latitude', 'longitude'])['location'].transform(
            lambda x: x.mode().iloc[0] if not x.mode().empty else x.iloc[0])

        # ---------- Split into 3NF tables ----------
        locations = (combo_final[['location', 'latitude', 'longitude']]
                     .dropna().drop_duplicates(subset=['latitude', 'longitude'])
                     .reset_index(drop=True))
        events = combo_final[['event_id', 'event_name', 'series', 'event_type',
                              'event_year', 'event_date', 'location']]

        # source describes the event, not the result (one source per event_id)
        source = pd.read_csv('data/raw/ironman_dataset_deidentified_v4.csv',
                             usecols=['event_id', 'source'], dtype={'event_id': str}).drop_duplicates()
        events = events.merge(source, on='event_id', how='left', validate='many_to_one')

        events.to_csv('data/processed/events.csv', index=False)
        locations.to_csv('data/processed/locations.csv', index=False)

## weather: one row per location and date; time zone moves to locations (3NF)
    def make_weather(self):
        weather = pd.read_parquet('data/raw/weather.parquet')
        locations = pd.read_csv('data/processed/locations.csv')

        # timezone depends only on location -> it belongs in locations, not weather
        locations = locations.drop(columns='timezone', errors='ignore')  # safe to rerun
        location_tz = weather[['location', 'timezone']].drop_duplicates()
        locations = pd.merge(locations, location_tz,
                             on='location',
                             how='left',
                             validate='one_to_one')
        weather = weather.drop('timezone', axis=1)

        dups = weather.duplicated(subset=['location', 'event_date'], keep=False).sum()
        print(f"{len(weather)} weather rows; {dups} duplicated on location + event_date.")
        print(f"{locations['timezone'].isna().sum()} locations have no time zone (no weather requested for them).")

        weather.to_csv('data/processed/weather.csv', index=False)
        locations.to_csv('data/processed/locations.csv', index=False)


# Document data

## load the processed tables with their database types
    def load_processed(self):
        results = pd.read_csv('data/processed/results.csv', dtype={'event_id': str})
        events = pd.read_csv('data/processed/events.csv', dtype={'event_id': str})
        locations = pd.read_csv('data/processed/locations.csv')
        weather = pd.read_csv('data/processed/weather.csv')

        # dates: event_date is a calendar day, so store it as DATE (not a timestamp)
        events['event_date']  = pd.to_datetime(events['event_date']).dt.date
        weather['event_date'] = pd.to_datetime(weather['event_date']).dt.date

        # sunrise/sunset are saved in UTC -> timezone-aware timestamps
        # (local time comes from locations.timezone)
        weather['sunrise'] = pd.to_datetime(weather['sunrise'], utc=True)
        weather['sunset']  = pd.to_datetime(weather['sunset'], utc=True)

        return {'results': results, 'events': events,
                'locations': locations, 'weather': weather}
    
    def pandas_df_to_dbml(self, df: pd.DataFrame, table_name: str, pk=None) -> str:
        """
        Converts a pandas DataFrame to a DBML string.

        Args:
            df: The pandas DataFrame to convert.
            table_name: The name of the table in the DBML schema.

        Returns:
            A DBML string representing the DataFrame schema.
        """
        pk = pk or []
        dbml_string = f"Table {table_name} {{\n"
        for column_name, column_type in df.dtypes.items():
            dbml_type = self.map_pandas_dtype_to_dbml_type(column_type)
            # added: columns of Python dates show as 'object' in pandas but are DATE in Postgres
            if pd.api.types.infer_dtype(df[column_name], skipna=True) == 'date':
                dbml_type = "date"
            settings = " [pk]" if column_name in pk else ""
            dbml_string += f"  {column_name} {dbml_type}{settings}\n"
        dbml_string += "}\n"
        return dbml_string

    def map_pandas_dtype_to_dbml_type(self, dtype) -> str:
        """Maps a pandas dtype to a DBML type."""
        dtype_name = str(dtype)
        if "int" in dtype_name:
            return "int"
        if "float" in dtype_name:
            return "float"
        if "datetime" in dtype_name:
            return "datetime"
        return "varchar"

    def make_dbml(self, path='docs/imdb.dbml'):
        dbml = ""
        for name, df in self.load_processed().items():
            dbml += self.pandas_df_to_dbml(df=df, table_name=name,
                                           pk=self.primary_keys[name]) + "\n"
        dbml += "\n".join(self.refs) + "\n"
        with open(path, 'w') as f:
            f.write(dbml)
        return dbml

# Upload to Docker DB

# Create new imdb DB
    def create_new_db(self):
        dbserver = psycopg.connect(
            user = 'postgres',
            password = self.POSTGRES_PASSWORD,
            host = 'localhost',
            port = '5432')
        dbserver.autocommit = True
        cursor = dbserver.cursor()
        try:
            cursor.execute('CREATE DATABASE imdb')
        except:
            cursor.execute('DROP DATABASE imdb')
            cursor.execute('CREATE DATABASE imdb')
        dbserver.close()

# docker compose up
    def data_to_postgres(self):
        engine = create_engine(self.engine)
        for name, df in self.load_processed().items():
            df.to_sql(name, con=engine, chunksize=1000, index=False, if_exists='replace')
            print(f"{name}: {len(df):,} rows loaded.")