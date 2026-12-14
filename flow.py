from ironman import ironman
from prefect import flow, task
import subprocess

im = ironman()

# Tasks
## Data wrangling into 3NF (raw source files are already in data/raw)
make_results = task(im.make_results, name='make_results')
make_events_locations = task(im.make_events_locations, name='make_events_locations')

## Raw weather extraction (needs the processed events + locations)
extract_weather = task(im.get_weather, name='extract_weather', retries=2, retry_delay_seconds=60)

## Weather into 3NF (moves timezone to locations)
make_weather = task(im.make_weather, name='make_weather')

## Document the schema
make_dbml = task(im.make_dbml, name='make_dbml')

## Launch docker
@task
def docker_launch():
    result = subprocess.run(['docker', 'compose', 'up', '-d', '--wait', 'postgres'], capture_output=True, text=True)
    print(result.stdout + result.stderr)
    result.check_returncode()

## Create new imdb DB (retries in case Postgres is still starting up)
create_new_db = task(im.create_new_db, name='create_new_db', retries=2, retry_delay_seconds=10)

## Upload processed data to postgres
data_to_postgres = task(im.data_to_postgres, name='data_to_postgres')

## Deploy to Neon
@task
def deploy_neon_dump():
    with open('imdb.dump', 'wb') as dump:
        result = subprocess.run(['docker', 'compose', 'exec', '-T', 'postgres',
                                 'pg_dump', '-U', 'postgres', '-d', 'imdb', '-Fc', '-v'],
                                stdout=dump, stderr=subprocess.PIPE,
                                encoding='utf-8', errors='replace')
    print(result.stderr)
    result.check_returncode()

@task
def deploy_neon_restore():
    with open('imdb.dump', 'rb') as dump:                # replaces "< imdb.dump"
        result = subprocess.run(['docker', 'compose', 'exec', '-T', 'postgres', 'sh', '-c',
                                 'pg_restore -v --no-owner --no-privileges --clean --if-exists '
                                 '-d "$NEON_DATABASE_URL_UNPOOLED"'],
                                stdin=dump, capture_output=True,
                                encoding='utf-8', errors='replace')
    print(result.stdout + result.stderr)
    result.check_returncode()


# Flow
@flow(name='imdb-pipeline', log_prints=True)
def imdb_pipeline():

    results = make_results.submit()
    events_locations = make_events_locations.submit(wait_for=[results])
    weather_raw = extract_weather.submit(wait_for=[events_locations])
    weather = make_weather.submit(wait_for=[weather_raw])
    docs = make_dbml.submit(wait_for=[weather])

    docker = docker_launch.submit()
    new_db = create_new_db.submit(wait_for=[weather, docker])

    to_postgres = data_to_postgres.submit(wait_for=[new_db])

    neon_dump = deploy_neon_dump.submit(wait_for=[to_postgres])
    neon_restore = deploy_neon_restore.submit(wait_for=[neon_dump])
    neon_restore.result()
    docs.result()

if __name__ == '__main__':
    imdb_pipeline()