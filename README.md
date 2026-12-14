# IRONMAN Results Explorer, powered by IMDB (IRONMAN Database)

The pipeline contained in this repository constructs the IRONMAN Database (IMDB) and then builds the IRONMAN Results Explorer Dashboard for athletes to explore their finish times relative to the population and other races. All data sources, links, and scripts for reproduction are below.

**Live dashboard:** [Ironman Results Explorer](https://ironman-results-explorer.onrender.com)

All resources supporting this dashboard are running on free tier services (Render and Neon), and slow loading times are primarily attributed to this.

---

## What this project does

As an IRONMAN athlete, I've wondered how my race experience and specifically my time may have been different if I had picked a different race or a different year. The race I completed was IRONMAN Chattanooga 2025, and it was hot (feels like 83°F), with no cloud cover (1% to be exact, [check out the dashboard](https://ironman-results-explorer.onrender.com/race)), but it's a down river swim, and that's part of the reason I chose it. So what if I had raced in 2024? Or I had raced IRONMAN Maryland instead?

These are the kind of questions that the dashboard seeks to help users answer. Athletes can explore 
1. Their own times against the full population on the "My mom thinks I'm fast" page (inspired by [RunRepeat](https://runrepeat.com/how-do-you-masure-up-the-runners-percentile-calculator) and [my favorite SPRINTS hat](https://getsprints.com/collections/v-p-hats/products/my-mom-thinks-i-run-fast-run-club-structured-vp-hat-unisex)).
2. Their own times in the distribution of a specific race, enhanced with weather information for that race on the "View a Race" page.
3. Their own times aligned to the distribution of another race, also enhanced with comparative weather information on the "Compare Two Races" page.

In the future, the "Compare all Races of a Series" will contain results distributions for a whole series, so that athletes can compare the race from their year to the all races from that series across years, with relative average weather statistics.

Hopefully, the "Research Corner" will be used to explore additional interesting questions more in depth, additional data sources for Course Profiles and enhancing information will be added, and general refinements will be completed in response to user feedback.

## Data sources

| Source | What it provides | Access | License |
|---|---|---|---|
| IRONMAN Results: Seffrin et al., Zenodo, v4, https://doi.org/10.5281/zenodo.19284673 (`ironman_dataset_deidentified.csv`) | Athlete-race records from 2002-2026. Includes swim, T1, bike, T2, run, and overall times in seconds. Per record finish status, age group, country, bib number, ranks, AWA points and leg distances. | CSV Download. No credentials required.  | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) |
| Event metadata: Nova-O2/ironman-data on GitHub (`all_subevents.csv` for official events, `race_metadata.csv` for CoachCox events)| Event names, dates, slugs and types which link to `event_id` in the results data | CSV Download. No credentials required. | Repository License is MIT — Copyright (c) 2026 Nova O2 Sports Science, underlying data is sourced from ironman.com and coachcox.co.uk. |
| Race locations: [Michael Driscoll](https://github.com/driscoll42), extension of his [IronmanMap](https://github.com/driscoll42/miscProjects/tree/master/IronmanMap) project (`Historical Ironman Race Locations (1978-2026).xlsx`)| Location data associated with races. Includes race, edition ID, season, host city, latitude, longitude, point role (host city vs course points). | Received directly from creator. | Used with permission of creator. |
| Weather: Open-Meteo Historical Weather API (https://archive-api.open-meteo.com/v1/archive) | Weather data in 18 daily variables per location and event date combination. Temperature and apparent temperature (°F), wind (mph), precipitation (in), cloud cover, humidity, sunrise and sunset times. | REST API. No key required. | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) |

- The IRONMAN Results data is available at https://doi.org/10.5281/zenodo.19284673, which always resolves to the latest version. This project uses v4, which was released on October 20, 2026. The associated article is available at https://doi.org/10.3390/sci8090265. The data covers results from 2002-2026 through the release date. The de-identified dataset, with athlete names removed, is openly available under the Creative Commons Attribution 4.0 International (CC BY 4.0) license.
- The Event metadata data is available through GitHub, and is associated to the results data by the `event_id` feature of our processed data. The two tables listed above are combined in order to build the full events table in this project.
- The Race locations data was provided by [Michael Driscoll](https://github.com/driscoll42), who originally built [IronmanMap](https://github.com/driscoll42/miscProjects/tree/master/IronmanMap). He worked with Gemini Deep Research and Codex to update the location map snapshot to cover the full history of races associated with the Results data. Locations have been spot checked for validation, and some have been updated during the data processing, but inconsistencies and missing information may exist. The data is used with permission by the creator.
- The Weather data is pulled via API calls to the Open-Meteo Historical Weather API. Example [usage code](https://open-meteo.com/en/docs/historical-weather-api) is available in the docs for python implementation. Responses were cached with `requests-cache` and retried with `retry-requests`. Data is free for non-commercial use, and is licensed under the Creative Commons Attribution 4.0 International (CC BY 4.0) license.


## How the pipeline works

The pipeline works using a Prefect flow named `imdb-pipeline`, which is available in `flow.py`.

The `flow.py` calls functions defined in `ironman.py` to complete the steps from
Raw → Enhanced → Processed → Loaded → Served.

The steps of the flow proceed as follows

| Step | Method in `ironman.py`, `flow.py`, or named `.py` file | Actions taken |
|---|---|---|
| 1 | `make_results` | Reads the raw v4 CSV data from the results source. Drops full duplicates, drops rows with all time columns null, fills missing bibs with `99999`, deduplicates on `bib`, `event_id` pairs, keeping the first row. Produces `results.csv`. |
| 2 | `make_events_locations` | Reads events files from GitHub source, and combines them. Filtered to only events found in results. Enhances events with Host City locations from Locations data source through 3 stages of joining based on matches of normalized names and keys. Closest event date is used to resolve any duplicates, and manual changes are made to edge cases. Produces `events.csv` and `locations.csv` |
| 3 | `get_weather` | Reads events and locations files from prior step. Filters to unique location-event_date pairs. Queries Open-Meteo API with latitude, longitude, and date to retrieve weather data variables. Produces `weather.parquet` |
| 4 | `make_weather` | Reads weather file from prior step and locations data from step 2. Moves `timezone` to locations data to achieve 3NF database and verifies unique weather rows. Produces `weather.csv` and updated `locations.csv`. |
| 5 | `make_dbml` | Reads all processed data files and produces `docs/imdb.dbml` for documentation.|
| 6 | `docker_launch` + `create_new_db` + `data_to_postgres` | Starts local Postgres 18.6 in docker, recreates `imdb` database, loads all processed data files to local database |
| 7 | `deploy_neon_dump` + `deploy_neon_restore` | Runs `pg_dump` to create `imdb.dump`, then `pg_restore` into Neon |
| Serve | `app.py` + `pages/` + `apphelp.py` | Support the Dash multipage app on Render, reading from Neon through the pooled URL | 

A key issue resolved in step 2, `make_events_locations`, is that of entity resolution. Since there is no shared ID between the events data and the locations data provided from the sources, helper functions were defined to assist with the matching based on normalized names. The functions `normalize_race_name` and `match_key` can be found in `ironman.py`.

## Database

The database is built on PostgreSQL 18.6 and hosted on a Neon free tier account. The database build is completed through the pipeline above.

**Documentation:** [IRONMAN Database (IMDB)](https://dbdocs.io/wft5tvvirginiaedu/IMDB)

The documentation highlights the 4 tables and relationship between them.
- `results`: All results data from the IRONMAN Database results Seffrin et al. dataset. Primary key is (`bib`, `event_id`).
- `events`: All unique events from the `results`, enhanced by the locations data provided. One event has many results. Primary key is `event_id`. 
- `locations`: All unique locations for `events`. One location has many events. Primary key is `location`.
- `weather`: Weather data for all `location`, `event_date` pairs. Each event links to one weather row on (`event_date`, `location`). Primary key is (`event_date`, `location`).

## Running this yourself

### What you need

The `.env.example` contains an example of all relevant credentials you need to create in order to reproduce this, specifically `POSTGRES_PASSWORD`, `NEON_DATABASE_URL_UNPOOLED`, and `NEON_DATABASE_URL_POOLED`. You can copy `.env.example` to `.env` and fill in your own values. The `.env` should always be included in your `.gitignore` file, so that it will not be committed accidentally. No API keys are needed for running this project. 

### Running it

Before running, Docker Desktop must be started. Python must be installed, and packages from `requirements-pipeline.txt` must be installed. The raw files from sources must be placed in `data/raw` manually, because most require download or receipt from creator.

After the setup is complete

```
python flow.py
```

This writes the 4 processed CSVs as output tables to `data/processed/`, while also writing out `data/raw/weather.parquet` along the way. It also creates the `imdb` artifacts of `docs/imdb.dbml` and `imdb.dump`, and builds the local database and the Neon database.

A full run takes around 15-20 minutes when the weather data is cached from a prior pull. The run may take 20-30 minutes if the weather data is being pulled for the first time.

For hosting on Render, `pip install -r requirements.txt` and `gunicorn app:server --threads 4` are used as settings for deploying the `app.py` file directly from this GitHub repository.

### Running the tests

Validation checks will be implemented based on the course templates currently provided in `tests/` and `data/sample`. Tests on this project's data are not currently implemented.

## Repository layout

```
ironman.py, flow.py             data pipeline code
app.py, apphelp.py, pages/      dashboard implementation (5 pages)
data/raw/                       source data, never edited
data/processed/                 derived data, reproducible from raw
data/scratch/                   scratch data used for some validation steps
data/archived/                  local data copies maintained for backup
data/sample/                    (template) small sample for tests to run against
docs/imdb.dbml                  database documentation artifact from data pipeline
notebooks/                      exploratory and development notebooks
tests/, .github/workflows/      (template) validation checks and unit tests
.env.example                    every variable the project needs, with placeholder values
Dockerfile, compose.yaml        sample files for local testing
```
**`data/*` deliberately not committed** due to size limitations. Data can be obtained from sources or upon request.

## Limitations

Some limitations of the dataset are consolidated below, organized by the data source. These considerations were addressed when possible in the pipeline, for the database, or on the dashboard.

**Results data**
- The results data is de-identified, but not anonymous. The authors cite this in their paper and dataset, because names are removed, but event, age group, bib, and splits could be matched to public results that show names.
- Two sources are merged in the creation of the results dataset, official IRONMAN results and the CoachCox platform. In the `events` table, there are 1,478 official and 703 events from the respective sources.
- The 2026 season is not complete, because the data is a historical point in time snapshot.
- The cleaning decisions made in the `ironman.py` file produces 3,611,521 results from the original 3,632,230 deposited.
    - 6,590 exact duplicate rows are dropped
    - 10,342 rows are dropped with no times and no finish status
    - 7 missing bibs are filled with `99999`. These were associated with unique `event_id`s
    - 3,777 (`bib`, `event`) duplicate pairs were dropped. From manual inspection, the first row showed it was usually more complete, reflecting an update to the result.
- The `bib` column and `rank_overall` column both use `99999` for missing data.
- Some races may not be IRONMAN and IRONMAN 70.3 distance events, but they are present in the dataset with the `event_type` of `im` or `im703`.
- Some races have cancelled legs, most often the swim, which may be reflected by 0 or missing values for `swim_sec`. This exception is handled in the app with an 80% cutoff to determine if a leg was cancelled, which provides a note on the "Compare Two Races" page. This has an impact on distances in events, percentile projections, and interpretations of the comparisons with times. Future work should identify these races and add columns to the database to account for changes to the distance.

**Events data**
- The `race_date` from `race_metadata.csv` appears to be one day early in the raw file, so the date is rebuilt from the Unix timestamp.
- The true `event_date` across all events is inconsistent between varying data sources. When combining events and locations datasets, the nearest date was used to assist with the entity resolution, and the rebuild from the Unix timestamp helped overall, but there are remaining cases where the dates are off by 1 to 84 days. Some of these are likely due to rescheduled events.
- Because there is no shared ID across sources for events, names, and locations, the three stage joining with manual fixes may not be completely accurate.
- 77 events did not match to any location. As a result, these events are also missing the `series` attribute, because that comes form the join with the location data.
- Series names are inconsistent across datasets and across years. This is why the "Compare all Races of a Series" page is "coming soon".
- The locations spreadsheet was built through AI-assisted research and spot checked for correctness. Overall, the consistency seems to hold, but there are manual fixes applied in `ironman.py`, which indicates that there could be additional issues.
- Each set of latitude-longitude coordinates is associated to the most frequent `location` name that was provided in the locations dataset. The column is not formatted consistently.
- The `location` attribute of an event is the host city, not specific points on the course.
- No course data is provided for any of the events. This is a significant limitation of the interpretive analysis for comparing race times in a more detailed way. GPX files, swim type, run type, etc. would provide significant detail for future research.
- There are some events missing from the database, because they do not exist in the results data. As a result, these are not searchable on the dashboard.

**Weather data**
- As mentioned in the events section, for any event that does not have a location or a date, there is no weather data provided.
- In addition to the 77 events with no location, 222 do not have a date, so this full set does not have any weather data pulled.
- The weather data is all aggregate and daily values for the host city. It does not provide hour-by-hour conditions aligned to the race times. This is another opportunity for future research alongside the updated course information.
- The weather data does not include water temperature.

## Use of Generative AI

I used Claude Desktop and Claude Code throughout the project. All written items of the README, database documentation, and associated report for course submission are my own writing, revised by AI for readability and language. In support of the writing, I asked AI to review all of my notes, rubrics, and submissions throughout the semester to consolidate relevant information in an outline for the final documentation.
During development, I used AI for ideation and data source research, for development and revision of code, and for review of the database structure. Specifically in creation of the dashboard, I provided mock-up designs and course examples to generate the dashboard pages with Claude Code. Those commits are tagged with `Assisted-by: Claude Code`.
As mentioned in the [Data sources](https://github.com/solsen17/ds6600-project#data-sources) section, the `locations` data used to enhance the `events` table was provided by [Michael Driscoll](https://github.com/driscoll42), who originally built [IronmanMap](https://github.com/driscoll42/miscProjects/tree/master/IronmanMap). He worked with Gemini Deep Research and Codex to update the location map snapshot to cover the full history of races. Locations have been spot checked for validation, but inconsistencies may remain.

## License

This code is licensed under [GPLv3](https://www.gnu.org/licenses/gpl-3.0.html).
The results data from Seffrin et al. is under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
The weather data from Open-Meteo is under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
The locations data is used with the creator's permission.
