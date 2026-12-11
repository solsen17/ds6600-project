"""Match events (all_subevents + race_metadata) to Edition IDs in the
Historical Ironman Race Locations workbook.

Usage in the notebook:
    from src.match_editions import match_editions
    matched, review = match_editions(events, new_locations)

`matched` = events with edition_id, match_tier, match_score columns.
`review`  = tier-3 fuzzy guesses to check by hand (save, fix, merge back).
"""
import re
import unicodedata
from difflib import SequenceMatcher

import pandas as pd

DROP_WORDS = r"\b(ironman|iron man|triathlon|half|the)\b"


def norm_name(s):
    """Lowercase, strip accents, the year, '70.3' and generic words."""
    s = unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode().lower()
    s = re.sub(r"\b(19|20)\d{2}\b", "", s).replace("70.3", "")
    s = re.sub(DROP_WORDS, "", s)
    s = re.sub(r"[^a-z0-9 ]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def infer_distance(event_type, event_name):
    if event_type == "him" or "70.3" in str(event_name):
        return "70.3"
    if event_type == "im" or re.search(r"ironman", str(event_name), re.I):
        return "140.6"
    return None


def name_score(a, b):
    """Blend of character similarity and word overlap (0-1)."""
    A, B = set(a.split()), set(b.split())
    jaccard = len(A & B) / max(len(A | B), 1)
    return 0.5 * SequenceMatcher(None, a, b).ratio() + 0.5 * jaccard


def match_editions(events, new_locations, date_tol_days=3):
    ev = events.reset_index(drop=True).copy()
    ev["dist"] = [infer_distance(t, n) for t, n in zip(ev.event_type, ev.event_name)]
    ev["key"] = ev.event_name.map(norm_name)
    ev[["edition_id", "match_tier", "match_score"]] = None

    # one row per edition (the host-city point)
    host = new_locations[new_locations["Point role"] == "Host city"].copy()
    host["key"] = host.Race.map(norm_name)
    host["dist"] = host.Distance.astype(str).replace({"Licensed early half": "70.3"})

    def assign(idx, tier, eids, score=1.0):
        ev.loc[idx, "edition_id"] = list(eids)
        ev.loc[idx, "match_tier"] = tier
        ev.loc[idx, "match_score"] = score

    # Tier 1: parent_slug + year == Edition ID, dates agree when both known
    t1 = (ev[ev.parent_slug.notna()].reset_index()
          .assign(eid=lambda d: d.parent_slug + "-" + d.event_year.astype(int).astype(str))
          .merge(host[["Edition ID", "Race date"]], left_on="eid", right_on="Edition ID"))
    date_ok = t1["Race date"].isna() | t1.event_date.isna() | \
        ((t1.event_date - t1["Race date"]).abs().dt.days <= date_tol_days)
    t1 = t1[date_ok]
    assign(t1["index"], "1 slug+year", t1["Edition ID"])

    # Tier 2: exact normalized name + season + distance, only where unambiguous
    h = host.groupby(["key", "Season", "dist"])["Edition ID"].agg(list).reset_index()
    h = h[h["Edition ID"].str.len() == 1].assign(eid=lambda d: d["Edition ID"].str[0])
    t2 = (ev[ev.match_tier.isna()].reset_index()
          .merge(h, left_on=["key", "event_year", "dist"], right_on=["key", "Season", "dist"]))
    assign(t2["index"], "2 exact name+year", t2["eid"])

    # Tier 3: best fuzzy guess within same season + distance -> REVIEW ONLY
    rows = []
    for i, r in ev[ev.match_tier.isna()].iterrows():
        block = host[host.Season == r.event_year]
        if r.dist:
            block = block[block.dist == r.dist]
        gap = (block["Race date"] - r.event_date).abs().dt.days if pd.notna(r.event_date) \
            else pd.Series(float("nan"), index=block.index)
        if (gap <= date_tol_days).any():
            block, gap = block[gap <= date_tol_days], gap[gap <= date_tol_days]
        if block.empty:
            continue
        # name decides; date only breaks ties (e.g. split Men/Women World Championships)
        scores = block.key.map(lambda k: name_score(r.key, k))
        top = scores[scores >= scores.max() - 1e-9].index
        ties = gap[top]
        j = ties.idxmin() if ties.notna().any() else top[0]
        n_tied = int((ties == ties.min()).sum()) if ties.notna().any() else len(top)
        rows.append((i, block.at[j, "Edition ID"], round(float(scores[j]), 2), n_tied > 1))
    for i, eid, sc, ambiguous in rows:
        assign([i], "3 fuzzy (review)", [eid], sc)
        ev.loc[i, "ambiguous"] = ambiguous

    review = (ev[ev.match_tier == "3 fuzzy (review)"]
              .merge(host[["Edition ID", "Race", "Race date"]], left_on="edition_id",
                     right_on="Edition ID", how="left")
              [["event_id", "event_name", "event_date", "edition_id", "Race", "Race date", "match_score", "ambiguous"]]
              .sort_values("match_score"))
    return ev.drop(columns=["key", "dist"]), review




import unicodedata

def match_key(name):
    """normalize_race_name + strip accents + drop every non-letter/digit,
    so "st.-george", "coeur-d'alene", "coeur-d-alene", "xi-an" all compare cleanly."""
    if pd.isna(name):
        return np.nan
    name = unicodedata.normalize('NFKD', str(name)).encode('ascii', 'ignore').decode()
    return re.sub(r'[^a-z0-9]', '', normalize_race_name(name))

# one row per edition: the host-city point
wb = new_locations[new_locations['Point role'] == 'Host city'].copy()
wb['key_slug'] = wb['norm_name'].map(match_key)   # from Edition ID, e.g. 'sanjuan'
wb['key_race'] = wb['Race'].map(match_key)        # from display name, e.g. 'puertorico'

events['key_slug'] = events['norm_name'].map(match_key)
events['key_name'] = events['event_name'].map(match_key)

def join_on(ev_key, wb_key, pool):
    m = pool.merge(wb[['Edition ID', 'event_type', 'event_year', 'event_date', wb_key]],
                   left_on=['event_type', 'event_year', ev_key],
                   right_on=['event_type', 'event_year', wb_key],
                   suffixes=('', '_wb'))
    # several editions with the same name in one year (split World Champs, Arizona 2008): closest date wins
    m['date_gap'] = (m['event_date'] - m['event_date_wb']).dt.days.abs()
    return m.sort_values('date_gap').drop_duplicates('event_id')[['event_id', 'Edition ID', 'date_gap']]

steps = [('key_slug', 'key_slug'),   # slug vs Edition ID slug
         ('key_name', 'key_race'),   # event name vs workbook Race name
         ('key_name', 'key_slug')]   # event name vs Edition ID slug
links, pool = [], events
for ev_key, wb_key in steps:
    m = join_on(ev_key, wb_key, pool).assign(match_step=f'{ev_key}~{wb_key}')
    links.append(m)
    pool = pool[~pool['event_id'].isin(m['event_id'])]

event_edition = pd.concat(links, ignore_index=True)
print('events matched :', f"{events['event_id'].isin(event_edition['event_id']).mean():.1%}")
print('results matched:', f"{results['event_id'].isin(event_edition['event_id']).mean():.1%}")
print(event_edition['match_step'].value_counts())