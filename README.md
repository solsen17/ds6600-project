# IRONMAN Results Explorer, powered by IMDB (IRONMAN Database)

One or two sentences: what data this pipeline collects, and what the dashboard lets someone see.

The pipeline contained in this repository constructs the IRONMAN Database (IMDB) and then builds the IRONMAN Results Explorer Dashboard for athletes to explore their finish times relative to the population and other races. All data sources, links, and scripts for reproduction are below.

**Live dashboard:** [Ironman Results Explorer](https://ironman-results-explorer.onrender.com)

---

## What this project does

As an IRONMAN athlete, I've wondered how my race experience and specifically my time may have been different if I had picked a different race or a different year. The race I completed was IRONMAN Chattanooga 2025, and it was hot (feels like 83°F), with no cloud cover (1% to be exact, [check out the dashboard](https://ironman-results-explorer.onrender.com/race)), but it's a down river swim, and that's part of the reason I chose it. So what if I had raced in 2024? Or I had raced IRONMAN Maryland instead?

These are the kind of questions that the dashboard seeks to help users answer. Athletes can explore 
1. Their own times against the full population on the "How fast am I really?" page (inspired by [RunRepeat](https://runrepeat.com/how-do-you-masure-up-the-runners-percentile-calculator)).
2. Their own times in the distrubition of a specific race, enhanced with weather information for that race on the "View a Race" page.
3. Their own times aligned to the distribution of another race, also enhanced with comparative weather information on the "Compare Two Races" page.

In the future, the "Compare all Races of a Series" will contain results distributions for a whole series, so that athletes can compare the race from their year to the all races from that series across years, with relative average weather statistics.

Hopefully, the "Research Corner" will be used to explore additional interesting questions more in depth, additional data sources for Course Profiles and enhancing information will be added, and general refinements will be completed in response to user feedback.

## Data sources

| Source | What it provides | Access | License |
|---|---|---|---|
| *e.g. Example.gov API* | *daily observations, 2019–present* | *REST API, key required* | *public domain* |
| | | | |
| | | | |

At least two sources with a relationship between them — that's a project requirement, and it's where the interesting problems live.

For each source, note anything a future reader would need: rate limits, pagination quirks, how far back the data goes, whether the license permits redistribution.

## How the pipeline works

Raw → cleaned → loaded → served. A few sentences, or a list of steps, describing what happens in what order and which script does it.

```
src/extract.py     pulls from the APIs, writes to data/raw/
src/transform.py   cleans, resolves identities, writes to data/processed/
src/load.py        loads into the database
src/app.py         the Dash app the deployment runs
```

Rename these however you like — just make sure the README matches what's actually there.

## Database

Which engine, how many tables, and what the relationship between them is.

The database is built on PostgreSQL 18.6 and hosted on a NEON free tier account. The database build is completed through the pipeline above.

**Documentation:** [IRONMAN Database (IMDB)](https://dbdocs.io/wft5tvvirginiaedu/IMDB)

The documentation highlights the 4 tables and relationship between them.
- `results`: All results data from the IRONMAN Database results dump.
- `events`: All unique events from the `results`, enhanced by the locations data provided.
- `locations`: All unique locations for `events`.
- `weather`: Weather data for all location - event_date pairs.

## Running this yourself

### What you need

The `.env.example` contains an example of all relevant credentials you need to create in order to reproduce this. You can copy `.env.example` to `.env` and fill in your own values. The `.env` should always be included in your `.gitignore` file, so that it will not be committed accidentally.

### Running it

```
docker compose build
docker compose up
```

Say roughly how long a full run takes and what it writes. If there's a step that has to happen first — a database migration, an initial backfill — say so here.

### Running the tests

The validation checks run against `data/sample/`, so they work without credentials or a network:

```
pytest
```

## Repository layout

```
data/raw/          untouched source data, never edited
data/processed/    derived data, reproducible from raw
data/sample/       small committed sample the tests run against
src/               pipeline code
tests/             validation checks and unit tests
docs/              database documentation, notes
.env.example       every variable this project needs, with placeholder values
```

**`data/raw/` is deliberately not committed** if your raw data is large or its license prohibits redistribution. If that's your situation, delete this sentence and say instead where the raw data actually lives and how someone would obtain it.

## Limitations

What this data doesn't cover, what your entity matching probably missed, which numbers a reader shouldn't lean on. Being specific here is worth real points on the final report, and it's much easier to write in October, when you've just hit the problem, than in December.

## Use of Generative AI

I used Claude Desktop and Claude Code throughout the project. All written items of the README, database documentation, and associted report for course submission are my own writing, revised by AI for readibility and language. In support of the writing, I asked AI to review all of my notes, rubrics, and submissions throughout the semester to consolidate relevant information in an outline for the final documentation.
During development, I used AI for ideation and data source research, for development and revision of code, and for review of the database structure. Specifically in creation of the dashboard, I provided mock-up designs and course examples to generate the dashboard pages with Claude Code. Those commits are tagged with `Assisted-by: Claude Code`.
As mentioned in the [Data sources](https://github.com/solsen17/ds6600-project#data-sources) section, the `locations` data used to enhance the `events` table was provided by [Michael Driscoll](https://github.com/driscoll42), who originally built [IronmanMap](https://github.com/driscoll42/miscProjects/tree/master/IronmanMap). He worked with Gemini Deep Research and Codex to update the location map snapshot to cover the full history of races. Locations have been spot checked for validation, but inconsistencies may remain.

## License

Pick one, or state that the code is unlicensed and the data belongs to its original sources.
