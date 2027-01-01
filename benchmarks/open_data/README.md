# Open GIS data benchmark

A fixed set of small samples from public GIS data sites, with the answers a good field dictionary should give. Run it before and after a change to see what improved and what broke. It is a development tool and is not part of the toolbox archives.

## Run it

```
python benchmarks/open_data/score.py SNAPSHOT.zip
```

The command needs only Python 3.13. It takes about a second and uses no network. It compares the result with `baseline.json`, lists each item that improved or got worse, and returns 1 if anything got worse. Use `--failures right_unit` to list the failing fields of one check. After an accepted improvement, run it with `--save` and commit the new baseline with the change.

The snapshot holds real published records, so it is not stored in Git. The maintainer keeps it. The baseline records its SHA-256 and the scorer refuses to compare results from another snapshot.

## What it contains

47 datasets from 26 publishers give 70 layers and tables, 1,367 fields and 13,083 rows. Each layer has at most 300 rows, spread evenly over the records that were read.

| Publisher | Samples | What they test |
|---|---|---|
| Natural Earth | Countries, places, rivers | Shapefiles, up to 168 short field names, names in 26 language columns, `-99` markers |
| USGS National Map and Geographic Names | Hydrography, boundaries, transport, place names | File geodatabases, coded domains, subtypes, Z values, related tables, pipe-delimited text |
| NOAA | Daily weather, climate records, stations | Codes such as `SLP` and `FRSHTT`, imperial units, `999.9` and `-999.9` markers, fixed-width text |
| Esri sample server | Water network, damage, parcels, earthquakes, census and 10 more | ArcGIS services, aliases, domains, subtypes, editor tracking, related tables, contact details |
| Overture Maps | Riyadh places, buildings and roads, Saudi divisions | GeoParquet, Arabic values, UUIDs, contact details |
| Mobility Database | Canberra timetable | Six linked GTFS tables |
| GBIF and iNaturalist | Species records, observers | People named in scientific data |
| Humanitarian Data Exchange, GADM | Saudi administrative areas | The COD-AB column scheme, Arabic names, `NA` markers |
| Eurostat, US Census Bureau, PDOK, IBGE, Opendatasoft | Regions, census tracts, provinces, municipalities, countries | National coding systems, Dutch and Portuguese field names |
| NYC Open Data, USGS Earthquake Hazards, GeoNames, HydroSHEDS | Street trees, earthquakes, Qatar place names, river basins | Short scientific names, state plane coordinates, `-9999` markers |
| Qatar Open Data, Base Adresse Nationale | Wells, accidents, French addresses | Transliterated Arabic field names, numbers stored as text, address parts |
| OpenAQ, Ookla, Google, Etalab | Air quality, network speed, buildings, French communes | Measurements, tiles, confidence values, French field names |

`sources.json` lists every address and its terms. `expected.json` holds the answers, written from the publishers' documentation. Fields where either decision is reasonable, such as an agency's public telephone number, are marked `either` and are not scored for privacy.

## Read the score

Each check is a percentage of the items it can test, and the overall figure is their plain average. Look at the checks, not only the average: a check with 12 items moves it as much as one with 900. The baseline of 62.7% belongs to tool version 008, which added missing-value markers and more units. Earlier revisions scored 41.5%, 42.4% and 50.8% on the same samples. Several checks start at zero because the profile does not have a place for the answer yet. When it gains one, extend the small adapter functions in `score.py`.

## Limits

- The scorer starts after ArcPy has read the data. It does not test the ArcGIS Pro readers, the form, geometry checks or optional statistics. Use `tests/smoke_pro.py` for those.
- Samples keep the geometry type, not the shapes. Measures (M) and raster data are not covered.
- Names, telephone numbers, email addresses and free text that could identify people are replaced with invented values before storage. Nested Overture records are flattened into columns named here.
- The Esri layers are public test services that anyone can edit. Some values are test entries.
- Wrong answers are found only for the fields listed in `expected.json`. A new correct unit for an unlisted field counts as wrong until it is added there.

## Collect a new snapshot

Install `pyogrio` and `pyarrow` in a separate environment, then run `python benchmarks/open_data/collect.py NEW.zip`. To add sources without changing the existing samples, use `--extend OLD.zip`. Publishers change their data, so a new snapshot needs a new baseline from the unchanged toolbox first. Add a source in `sources.json` and its answers in `expected.json`. The scorer reports expectations that the samples cannot test.
