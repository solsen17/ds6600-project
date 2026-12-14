# IRONMAN Results Explorer, powered by IMDB (IRONMAN Database)

The pipeline contained in this repository constructs the IRONMAN Database (IMDB) and then builds the IRONMAN Results Explorer Dashboard for athletes to explore their finish times relative to the population and other races. All data sources, links, and scripts for reproduction are below.

**Live dashboard:** [Ironman Results Explorer](https://ironman-results-explorer.onrender.com)

---

## What this project does

As an IRONMAN athlete, I've wondered how my race experience and specifically my time may have been different if I had picked a different race or a different year. The race I completed was IRONMAN Chattanooga 2025, and it was hot (feels like 83°F), with no cloud cover (1% to be exact, [check out the dashboard](https://ironman-results-explorer.onrender.com/race)), but it's a down river swim, and that's part of the reason I chose it. So what if I had raced in 2024? Or I had raced IRONMAN Maryland instead?

These are the kind of questions that the dashboard seeks to help users answer. Athletes can explore 
1. Their own times against the full population on the "My mom thinks I'm fast" page (inspired by [RunRepeat](https://runrepeat.com/how-do-you-masure-up-the-runners-percentile-calculator) and [my favorite SPRINTS hat](https://getsprints.com/collections/v-p-hats/products/my-mom-thinks-i-run-fast-run-club-structured-vp-hat-unisex)).
2. Their own times in the distrubition of a specific race, enhanced with weather information for that race on the "View a Race" page.
3. Their own times aligned to the distribution of another race, also enhanced with comparative weather information on the "Compare Two Races" page.

In the future, the "Compare all Races of a Series" will contain results distributions for a whole series, so that athletes can compare the race from their year to the all races from that series across years, with relative average weather statistics.

Hopefully, the "Research Corner" will be used to explore additional interesting questions more in depth, additional data sources for Course Profiles and enhancing information will be added, and general refinements will be completed in response to user feedback.

## Data sources
De-identified dataset of 3,632,230 athlete-race records from 2,180 race-years of IRONMAN® and IRONMAN® 70.3 events held worldwide between 2002 and 2026. Each record contains swim, first transition (T1), cycling, second transition (T2), running and overall times in seconds, together with finish status, age group, country, bib number, finishing ranks, All World Athlete qualification points and distance completed per segment.

| Source | What it provides | Access | License |
|---|---|---|---|
| IRONMAN Results: Seffrin et al., Zenodo, v4, https://doi.org/10.5281/zenodo.19284673 (`ironman_dataset_deidentified.csv`) | Athlete-race records from 2002-2026. Includes swim, T1, bike, T2, run, and overall times in seconds. Per record finish status, age group, country, bib number, ranks, AWA points and leg distances. | CSV Download. No credentials required.  | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) |
| Event metadata: Nova-O2/ironman-data on GitHub (`all_subevents.csv` for official events, `race_metadata.csv` for CoachCox events)| Event names, dates, slugs and types which link to `event_id` in the results data | CSV Download. No credentials required. | Repsitory License is MIT — Copyright (c) 2026 Nova O2 Sports Science, underlying data is sourced from ironman.com and coachcox.co.uk. |
| Race locations: [Michael Driscoll](https://github.com/driscoll42), extension of his [IronmanMap](https://github.com/driscoll42/miscProjects/tree/master/IronmanMap) project (`Historical Ironman Race Locations (1978-2026).xlsx`)| Location data associated with races. Includes race, edition ID, season, host city, latitude, longitude, point role (host city vs course points). | Received directly from creator. | Used with permission of creator. |
| Weather: Open-Meteo Historical Weather API (https://archive-api.open-meteo.com/v1/archive) | Weather data in 18 daily variables per locaiton and event date combination. Temperature and apparent temperature (°F), wind (mph), precipitation (in), cloud cover, humidity, sunrise and sunset times. | REST API. No key required. | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) |

- The IRONMAN Results data is available at https://doi.org/10.5281/zenodo.19284673, which always resolves to the latest version. This project uses v4, which was released on October 20, 2026. The associated article is available at https://doi.org/10.3390/sci8090265. The data covers results from 2002-2026 through the release date. The de-identified dataset, with athlete names removed, is openly available a Creative Commons Attribution 4.0 International (CC BY 4.0) license.
- The Event metadata data is available through GitHub,and is associated to the results data by the `event_id` feature of our processed data. The two tables listed above are combined in order to build the full events table in this project.
- The Race locations data was provided by [Michael Driscoll](https://github.com/driscoll42), who originally built [IronmanMap](https://github.com/driscoll42/miscProjects/tree/master/IronmanMap). He worked with Gemini Deep Research and Codex to update the location map snapshot to cover the full history of races associated with the Results data. Locations have been spot checked for validation, and some have been updated during the data processing, but inconsistencies and missing information may exist. The data is used with permission by the creator.
- The Weather data is pulled via API calls to the Open-Meteo Historical Weather API. Example [usage code](https://open-meteo.com/en/docs/historical-weather-api) is availble in the docs for python implementation. Responses were cached with `requests-cache` and retried with `retry-requests`. Data is free for non-commercial use, and is licsnsed under the Creative Commons Attribution 4.0 International (CC BY 4.0) license.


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
| 4 | `make_weather` | Reads weather file from prior step and locations data from step 2. Moves timeone to locations data to achieve 3NF database and verifies unique weather rows. Produces `weather.csv` and updated `locations.csv`. |
| 5 | `make_dbml` | Reades all processed data files and produces `docs/imd.dbml` for documentation.|
| 6 | `docker_launch` + `create_new_db` + `data_to_postgres` | Starts local Postgres 18.6 in docker, recreates `imdb` database, loads all processed data files to local database |
| 7 | `deploy_neon_dump` + `deploy_neon_restore` | Runs `pg_dump` to create `imdb.dump`, then `pg_restore` into Neon |
| Serve | `app.py` + `pages/` + `apphelp.py` | Support the Dash multipage app on Render, reading from Neon through the pooled URL | 

A key issue resolved in step 2, `make_events_locations`, is that of entity resolution. Since there is no shared ID between the events data and the locations data provided from the sources, helper functions were defined to assist with the matching based on normalized names. The functions `normalize_race_name` and `match_key` can be found in `ironman.py`.

## Database

The database is built on PostgreSQL 18.6 and hosted on a Neon free tier account. The database build is completed through the pipeline above.

**Documentation:** [IRONMAN Database (IMDB)](https://dbdocs.io/wft5tvvirginiaedu/IMDB)

The documentation highlights the 4 tables and relationship between them.
- `results`: All results data from the IRONMAN Database results dump. Primary key is (`bib`, `event_id`).
- `events`: All unique events from the `results`, enhanced by the locations data provided. One event has many results. Primary key is `event_id`. 
- `locations`: All unique locations for `events`. One location has many events. Primary key is `location`.
- `weather`: Weather data for all `location`, `event_date` pairs. Each event links to one weather row on (`event_date`, `location`). Primary key is (`event_date`, `location`).

## Running this yourself

### What you need

The `.env.example` contains an example of all relevant credentials you need to create in order to reproduce this. You can copy `.env.example` to `.env` and fill in your own values. The `.env` should always be included in your `.gitignore` file, so that it will not be committed accidentally.

### Running it

Before running, Docker Desktop must be started. Python must be installed, and packages from `requirements-pipeline.txt` must be installed. The raw files from sources must be placed in `data/raw` manually, because most require download or receipt form creator.

After the setup is complete

```
python flow.py
```

This writes the 4 processed CSVs as output tables to `data/processed/`, while also writing out `data/raw/weather.parquet` along the way. It also creates the `imdb` artifacts of `docs/imdb.dbml` and `imdb.dump`, and builds the local database and the Neon database.

A full run takes around 20-30 minutes, primarily due to the collection of the weather data.

For hosting on Render, `pip install -r requirements.txt` and `gunicorn app:server` are used as settings for deploying the `app.py` file directly from this GitHub repository.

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
Dockerfile, compoase.yaml       sample files for local testing
```
**`data/*` deliberately not committed** due to size limitations. Data can be obtained from sources or upon request.

## Limitations

What this data doesn't cover, what your entity matching probably missed, which numbers a reader shouldn't lean on. Being specific here is worth real points on the final report, and it's much easier to write in October, when you've just hit the problem, than in December.




## Use of Generative AI

I used Claude Desktop and Claude Code throughout the project. All written items of the README, database documentation, and associted report for course submission are my own writing, revised by AI for readibility and language. In support of the writing, I asked AI to review all of my notes, rubrics, and submissions throughout the semester to consolidate relevant information in an outline for the final documentation.
During development, I used AI for ideation and data source research, for development and revision of code, and for review of the database structure. Specifically in creation of the dashboard, I provided mock-up designs and course examples to generate the dashboard pages with Claude Code. Those commits are tagged with `Assisted-by: Claude Code`.
As mentioned in the [Data sources](https://github.com/solsen17/ds6600-project#data-sources) section, the `locations` data used to enhance the `events` table was provided by [Michael Driscoll](https://github.com/driscoll42), who originally built [IronmanMap](https://github.com/driscoll42/miscProjects/tree/master/IronmanMap). He worked with Gemini Deep Research and Codex to update the location map snapshot to cover the full history of races. Locations have been spot checked for validation, but inconsistencies may remain.

## License

Pick one, or state that the code is unlicensed and the data belongs to its original sources.

This code is licensed under [GPLv3](https://www.gnu.org/licenses/gpl-3.0.html).
The results data from Seffrin et al. is under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
The weather data from Open-Meteo is under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
The locations data is used with the creator's permission.
