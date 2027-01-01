# 006 · Field meanings, keys and links

Status: Approved, 2026-12-23. All three stages are built.

The goal is excellent results from plain Python, without AI, on every kind of data.

## Problem

Measured on the branch of specification 005 with the open data benchmark:

1. Only 214 of 1,207 filled fields get a meaning that adds to the name, and 80 of 408 agree with the publisher. This is the weakest part of the output.
2. The field that identifies a record is found in 16 of 50 tables.
3. No link between tables is stated.

The benchmark is small and was in view while earlier rules were written. For this work, 1,625 more public tables with 40,092 fields were collected from the catalogues of 13 Socrata sites and Opendatasoft. They were split in two before anyone read them. One half guided the rules. The other half was kept for a single blind test.

## Meanings

- FR1. Build a meaning from the field name with word lists that ship inside the toolbox. `insp_date` becomes "Date of the inspection". `applicant_last_name` becomes "Last name of the applicant".
- FR2. Every part of the name must be a known word or a known short form. One unknown part leaves the meaning empty. Leave out short forms with several common readings, such as `st`, `cd` and `dist`.
- FR3. Split joined names such as `lastupdate` only when every part is a known word.
- FR4. Translate French, Spanish, Portuguese, Italian, Dutch and German names into English. Require several words of that language in the same table first.
- FR5. Recognize published standards from several of their field names together, then use their definitions, documented units and date roles: GTFS, Darwin Core, NOAA daily summaries and stations, US Census TIGER/Line, USGS National Map and earthquakes, GeoNames, HydroBASINS, GADM, Eurostat GISCO, Natural Earth, the French address base, Ookla and New York City geography. Record the standard as the basis.
- FR6. When the name is already plain English, such as `vehicle_color`, show it as readable text with the basis "field name". It does not count as a new meaning in the benchmark or as an answered field in the form.
- FR7. Keep the present order: the author's answer, a shared definition, an informative alias, then these rules.
- FR8. Screen the spelled-out name for personal data too, so `acct_num` is treated as an account number. Hiding too much is safer than showing a person.

## Keys

- FR9. Mark a field as the key when every row has a value, no value repeats, and its name or a recognized standard says it identifies something. Never choose a measurement, a date, a personal field, or an ArcGIS row number such as `OBJECTID`.
- FR10. Mark one key for each table. Combinations of fields stay out of this version.
- FR11. Stop comparing at the first repeated value. Give up above one million different values and say nothing.

## Links

- FR12. State a link when two tables share a field name, the field is unique in one of them, and at least 80% of the different values in the other are found there. Never link on general names such as `id` or `code`.

Three cases were added on 2026-12-24, because the first version missed them:

- FR13. Link a field to the key of another table under a different name when the layer name explains it: `region_id` to `id` or `reg_id` in Regions. Require 95% of the different values, the same kind of identifier (number or code) and only one possible table.
- FR14. Compare a number with text when the text holds plain numbers. State nothing when two codes, such as `7` and `007`, would become the same number.
- FR15. A field stored as Double can be a key or a link while every value is a whole number. Its name must be clear, such as `region_id` and not `fluid`.

An independent review added these rules:

- FR16. A field refers to one table at most, and Regions never refers to a table about its regions. In order: a table named exactly after the field that has the same field (`region_id` in Regions), a table named exactly after it by its key (`id` in Regions), a table with the same unique field, then a table whose name only ends with the word by its key (`id` in Old regions). That last word needs to be the only match, and the map must have no layer named exactly after the field. Region lookup and Region names are tables of regions. A table whose name only ends with the word comes last while the field uses less than half of it. Of several editions, take one that is no backup, then the one with the date of the layer that refers to it, then the one in the nearest group, then the current or newest one. North and South are two areas and not editions, so the nearest group comes first there. Of several tables, take the best match, then the one with more records. A main table with a few repeated or empty values is not replaced by another table. When they are equal, state nothing, unless they are copies of one layer. Editions, backups and copies of one table never refer to each other. Two other tables of the same records are linked once, toward the table named after them or the more complete one. The values of a general name such as `id` are kept only up to 250,000 records, so nothing is linked to the `id` of a larger table, and no other table takes its place unless it is named after the same field and holds it. The owner in `GIS.Regions`, the ending in `regions.csv` and a date such as 2024 or 20241231 are not part of the subject, but `Level 1` and `Level 2` are different subjects.
- FR16a. Row numbers that ArcGIS writes, such as `ORIG_FID`, `FID_Regions`, a numeric `gridcode` and the `pointid` of a raster tool, are neither keys nor links. A count such as `units_no` does not refer to Units.
- FR17. Leave confirmed placeholders such as `N/A` out of the comparison.
- FR18. A short form with one common reading counts as the word, such as `bldg` for Buildings. Other short forms are accepted only for the key inside its own table, such as `reg_id` in Regions. `park_id` never links to Parking.
- FR19. Compare like with like: a number such as `route_number` is never linked to `id`.

Accepted limits of the links. The author reviews every link, so a missing link is preferred to a wrong one:

- Values and names are evidence and not proof. Two unrelated tables can hold the same small numbers under the same field name. When the main table is not in the map, another table where the field is unique can be stated, such as hospitals with one row for each region.
- A table with more than 1,000,000 different keys is known only by its name. Its rows are not checked for later repeats. The same applies to an `id` after 1,000 repeated rows. Links that could belong to it are left out.
- Layer names are read in English. The rules know common dates, versions, backups, owners, group layers and the default names of ArcGIS Pro outputs such as `Regions_Clip`. An unusual name can hide a link or give a side table its place. The latest year counts as the newest edition, so a plan such as Zones 2040 comes before Zones 2024.
- When the current table calls its key `id` and holds less than 95% of the values, another table with the same field name can be stated.

## Compatibility

Keep `format` at 1. Add `key` to a field and `relationships` to the profile, only when there is something to say. Suggested meanings, units and roles change on purpose. Rows are never changed and nothing leaves the computer.

## Evidence from a trial

A trial was built outside the repository.

| Open data benchmark | Now | Trial |
|---|---|---|
| Meaning that adds to the name | 17.7% | 63.9% |
| Meaning agrees with the publisher | 19.6% | 84.3% |
| Right unit | 48.7% | 79.0% |
| Date roles | 44.4% | 100% |
| Key found | 32.0% | 86.0% |
| Links stated | 0% | 54.5% |
| Average of all checks | 62.7% | 88.2% |

This score favours the trial, because its standards cover many of the same publishers. The blind half gives the fairer picture:

| Blind half: 837 tables, 20,273 fields | Now | Trial |
|---|---|---|
| Fields with a new meaning | 1.9% | 20.2% |
| Plain English names shown as text | 0% | 27.6% |
| Left empty for the author | 98.1% | 52.2% |

- One reviewer, the author of the rules, read 150 random blind meanings beside the publisher's label. 143 were right and 7 were wrong or misleading, about 95% right. The wrong ones: French `nombre_lots` and `nombre_appartement` read as an identifying number instead of a count, `nom_dep_min` (lower case) read as a minimum, `com_name` and `com_code` where the table's language was not recognized, `vol_requests` read as volume, and a year dropped from `age_0_20_2014`. They were left as found.
- The whole engine ran on rows from 129 blind tables without an error. It hid nine more fields as personal, eight of them addresses or accounts, and showed none that was hidden before.
- 34 keys were marked from at most 1,000 rows. 24 could be checked against the full published table and 19 were unique there. The toolbox reads every row, so it would reject the other five.
- The scan took 6% longer on 200,000 synthetic rows, without ArcPy.
- Four offline tests failed in the trial, because they expect an empty meaning where there is now one. Decide each one during implementation.

## Acceptance

- The benchmark average reaches at least 85% and no check falls below its baseline.
- A new blind sample, not used here, reaches at least 95% right among 150 meanings.
- The seven known mistakes above are corrected or left empty.
- Invented data covers each rule, both accepted and refused, including a table in each language.
- A format 1 exporter accepts a pair from the changed toolbox.
- The ArcGIS Pro smoke test passes on a licensed machine, with a key and a link between two tables.
- The Python part of the scan is at most 15% slower than before, and memory stays bounded on five million rows.

## Result of the meanings stage

| Open data benchmark | Before | After |
|---|---|---|
| Meaning that adds to the name | 17.7% | 61.6% |
| Meaning agrees with the publisher | 19.6% | 85.3% |
| Right unit | 48.7% | 79.0% |
| Date roles | 44.4% | 100% |
| Average of all checks | 62.7% | 79.0% |

Keys, links and privacy checks are unchanged. The 85% target needs the next two stages.

- The publisher check also passes when a meaning only repeats a clear name, which 212 of the 408 names would do alone. Counting only right meanings that add to the name, the result rose from 66 to 297 of 408.
- A comparison with other tools found two wrong guesses in the earlier rules: `AMERI_ES` as Spanish and `NAME_ID` as a key. Endings such as `_ar` now mean a language only after a name or label, or beside the same field in another language. `WOE_ID` no longer gets the empty phrase "Key for woe". This removed 26 unsupported meanings from the benchmark.

- A second blind sample was collected after the rules were corrected: 1,213 tables with 26,716 fields from the catalogues of 22 Socrata sites, none used before. 17.0% of the fields got a new meaning, 33.4% were already readable names and 49.6% stayed empty.
- The author of the rules read 150 random meanings once, before any further change. 143 were right and 7 were wrong or unclear, about 95%. Common fields such as `latitude` recur, so the 150 cover 131 different names. Most of the sites are in the United States, so this says little about the other languages.
- The 7 were `percent_households_with_income_5`, `pct90`, `administered_dose1_pct_agegroup`, `alt_name`, `count_consistent_grade_level`, `studentcount_organizationtotal` and `cityname_location2_zip`. The first three now stay empty and `alt_name` is corrected. The last three remain. The sample was not scored again.
- A format 1 exporter accepted the pairs of all 47 benchmark sources. Its output changed only where a meaning, unit or date role changed.
- The ArcGIS Pro 3.8 smoke test passed on 2026-12-24 with the default selection and small invented data.
- The scan of 200,000 synthetic rows took the same time as before, within the noise of the test machine.

## Result of the keys stage

- The benchmark finds the key in 43 of 50 tables, up from 16. The average rises from 79.0% to 83.5% and no item is worse. Of the seven missing ones, four need several fields together, one is a date, one has a second unique identifier that was chosen instead, and `gbifid` is missed.
- In one benchmark table, GTFS stop times, `trip_id` is marked although the real key also needs `stop_sequence`. It is unique only in the sampled rows.
- On 320 New York City tables not used before, 57 keys were marked from at most 1,000 rows each. 50 were unique in the full published table. The toolbox reads every row, so it would reject the other seven.
- Record numbers that a standard documents, such as `ne_id`, are no longer hidden as if they were identity numbers. Three more benchmark fields are shown because of this.
- Values are remembered only for a field whose name can be a key, until the first repeat, and never beyond one million.

## Result of the links stage

- The benchmark states 6 of 11 documented links, up from none, and no undocumented link. The average rises from 83.5% to 88.1%, above the 85% target.
- Of the five that are missing, some have too few matching values because each table of the benchmark holds a sample.
- No new blind sample was used, because public catalogues rarely publish related tables together. Treat the result as a first indication.
- On five million synthetic rows with three identifying fields the scan took 5.7 instead of 4.9 seconds (16% longer) and used 200 MB instead of 14 MB. Each identifying field can add about 60 MB, or more for long text. With one such field the time is within the noise.

## Result of the added link cases

- The benchmark states 7 of 11 documented links, up from 6, and no undocumented link. The average rises from 88.1% to 88.8%.
- With all 70 benchmark layers treated as one map, no link between unrelated sources was stated.
- Layer names are read in English only. A layer with an Arabic name still links by a shared field name.

## Out of scope

Keys made of several fields, links between fields with different names that the layer name does not explain, Arabic words written in Latin letters, rasters, and any use of a language model.

## Data still missing from the tests

Rasters, measures (M), query layers, enterprise geodatabases, very large tables and Arabic field names. The benchmark also starts after ArcPy has read the data. Add Arabic field names and a large table first, then test the rest in ArcGIS Pro.
