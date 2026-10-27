## Data processing notes

Keeping track of decisions here so we can track them downstream.

Starting with Ironman Results Dataset (https://zenodo.org/records/23421027)

1. New dataset dropped (v4) on 20 October 2026. Downloaded now with well over 3.5 million records.
    - `ironman_dataset_deidentified_v4.csv`

2. Dropped duplicate rows.
    - 3625640 results are unique on all rows. 
    - 6590 full duplicates dropped.

3. Dropped rows where the following values are ALL null, because they don't offer any valuable insight to the project.
    - swim_sec
    - t1_sec
    - bike_sec
    - t2_sec
    - run_sec
    - overall_sec
    - finish_status
Record of what was dropped:
- 3615298 results are not null in the above values.
- 10342 were dropped.
    - Notably from the paper: "The remaining 10,342 records (0.4%) have no finish
status assigned." (i wonder why...)

4. There were 7 bib numbers that were null, but these records had data in them and were associated with unique event_ids. I replaced them with 99999.

5. There were 7554 duplicates where event_id and bib were the same, and all of these were 3777 pairs. By manual inspection, it appeared that the first row was more complete in many situations. I elected to drop duplicates with `keep = 'first'` in accordance with this.
- 3611521 results are not null in the time values. 
- 3777 were dropped.

6. Clean-up
- rename v4_final to `records`
- drop columns from records table
    - event_name
    - event_type
    - event_year

Now working with additional race data from GitHub (https://github.com/Nova-O2/ironman-data/tree/main/data)

1. Ingest supplemental data tables.
- Don't need event_uuids_full.csv, because all of those are contained in all_subevents.csv
- Join `all_subevents.csv` to main table on event_id and subevent_id (many to one)
- Join `race_metadata.csv` to main table on event_id and race_id (many to one)

Here's what I think I'm going to do
1. Join official event columns to the main table
2. Join coach cox's columns to the main table
3. Fill / condense the columns into
    - event name
    - event type
    - event_slug
    - event date
    - event year

That worked, but it's not really the best idea / what I should have done.

Instead, I'm going to create an events table and then join that with the locations data table. That's going to save time and space.

So, we'll join subevents.columns and race_metadata.columns together with a concat, because they should have individual id's

After those are slammed together, we'll run a loop over every event location to generate the lat-long.

Then we'll run a second loop over the lat-long and date pair to generate the weather table.

3 separate tables in 3nf
1. Records
2. Events
3. Weather

** SAVE FOR LATER **
- make the event_name column more standardized

Start with working on the subevent table.
1. Rename columns
    - subevent_name = event_name
    - subevent_id = event_id
    - subevent_date = event_date
    - year = event_year

2. Convert event_date to date format
    - YYYY-MM-DD

3. Drop the `reconstructed` column.

Next working on the race_metadata table.
1. Rename columns
    - race_name = event_name
    - race_id = event_id
    - race_type = event_type
    - race_date = event_date
    - race_year = event_year

2. Convert event_date to date format
    - YYYY-MM-DD

3. Drop the `unix_timestamp` column.

Now, concat the two tables together to make an events lookup table!

Merge records table with events_table and verify that it matches the prior merged table.
- Leave them separate to maintain 3NF, but just do a quick check to make sure the expected things are there.

Success!!

Next up, bringing the location data in to match with the events table. This way we can get the lat-long coordinates for each race that we need for the weather collection.

NOTE:
- is the URL from the website the same as the parent slug in the events table????
    - YEAH IT IS!
- that could get us most of the way there, with the exception of the coach cox stuff.
    - however, coach cox race names might be closer matches to the KML data, which could be a huge life saver

one thing to be aware of will be the yearly world champoinships that don't have a location name in them...


Clean up and merge time!
1. Keep only the columns i need from race locations
- Name
- Location
- URL
- Swim_Type
- Bike_Type
- Run_Type
- Air_Temp
- Water_Temp
- Airport
- Race_image
- Race_Month
- Race_Type

2. Drop the duplicates
- verified that they have the exact same information first.

3. Create the `parent_slug` column to match with events table.

4. Update duplicate values in parent_slug column to include 'w' and 'm' for men and women on recent 70.3 world championhsip events.

What's left to join things on?
- event_name
    - ex. ironman arizona, finland, canada, israel
    - all could/should have had slugs, but didn't

Applying this logic in some cases may be incorrect
- ex. 2005 ironman australia was held in a Forster/Tuncurry, New South Wales, Australia - marking the last time it was hosted there before moving to Port Macquarie in 2006.

For now, I'm just going to continue pushing forward to submit something today.

**ISSUE**
- just discovered there are duplicates in the events table with different event names representing the same race.
    - ex. Ironman Chattanooga has an official version with the slug and a coach cox version with no slug
    - it appears that the records are still all from the official source, so the duplicates in the events table won't be an issue at this moment.

what if we join on the normalized name and the race type instead? more races have this than just the slug
- this would apply to the duplicates (i.e. chatt) and the coach cox stuff with no slug (i.e. arizona)
- world champ may still be a special case

events table - fill NaN event_type with prefix of the slug
- im or im703

Steps:
1. events_tbl event_type - fill nan with im or im703 based on parent_slug
2. events_tbl event_type - replace 'him' with 'im703'
3. race_locations Race_type - replace `70.3` with 'im703' and 'Full' with 'im'
4. split slug for race_locations to get norm name
5. create normalized names for events_tbl
    1. split parent slug first
    2. fill na with normalized names from event_name
    3. check and clean up the issues
        - three with parentheses
6. on race_locations rename Race_Type to event_type
6. join events_tbl and race_locations based on type and norm name

world-championship may have to be ignored
many of the others outstanding should be resolved...
- uk?
- idk why vichy is that way
- coeur d'alene is the apostrphe
- italy is added to emilia romagna

There might have to be another better way to get this location data based on the parent slug or some other attribute


Starting the process over
1. filter the `events` table down to only those that exist in the `records` table


For today:
1. note that we are missing information and will need to revisit this events table to clean it up.
2. call the events table good enough with the locations we have
    - no easy overlap identified between left only and right only stuff
    - drop the 'right_only' rows
3. split the air temp and water temp columns (non atomic)
4. proceed with building the weather table based on the data we do have
5. Call it 3nf and submit :)


SO we have found out that we need to build a locations table separate from the weather table first, because events needs splitting up in order to reach the 3nf end state.

First, we're going to request all the locations data from the Nominatim API for the unique combinations of query parameters that we have.

- some are missing, but overall we have 90% coverage, it seems.


Then, we will have a set of unique 'locations' data, which we can use with the event date from the events table in order to query the weather API and build the weather table.

in the end, we should have the following tables
1. records
2. events
3. courses
4. locations
5. weather


Locations table is complete for now
- some might need to be manually verified later
- revisit along wiht the events.


Weather table time!
1. get all unique combinations of event location and date
    - join events and locations
    - subset to columns needed
        - locaiton, event_date, lat, lon
    - drop nas and duplicates
    - verify all dates are historical
2. hit that API :)
    - going for daily data instead of hourly (for right now)
        - max temp
        - min temp
        - max apparent temp
        - min apparent temp
        - uv index
        - max wind speed
        - max wind gusts
        - sunrise
        - sunset
        - precipitation sum
        - precipitation hours
        - precipitation probability max
        - mean temp
        - min temp
        - mean apparent temp
        - mean cloud cover
        - mean relative humidity
        - max relative humidity
        - min relative humidity
        - mean wind gusts
        - mean wind speed
    - we can pass the whole list as parameters, which is pretty freakin cool!
    - just need to make sure the daily dataframe at the bottom actually gets saved as one big table, like it's supposed to...

After weather data is collected, ensure it fits into 3nf.
