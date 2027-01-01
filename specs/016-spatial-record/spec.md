# 016 · Three more data checks and clearer keys

Status: Approved, 2026-12-26, without the GeoDCAT-AP statements. The checks come after the test on an enterprise geodatabase.

The list of records that break a rule gains three rules: the same feature drawn twice, dates in the wrong order and points at 0, 0. The usual run finds more keys, hides more names of people and says when no field of a layer was recognized as its identifier.

## What was compared

qsv 30.0.0 was built from its public source without its language model and run on 2026-12-26 on the 70 tables of the [open data benchmark](../../benchmarks/open_data/README.md). Both tools got the same title, description, publisher, licence and address.

| Question | Toolbox | qsv 30.0.0 |
|---|---|---|
| DCAT-AP files that pass the official 3.0.1 shapes | 70 of 70 | 0 of 70 |
| Croissant files that the official reader accepts | 70 of 70 | 70 of 70 |
| Personal fields whose values stay out of the output | 18 of 19 | 1 of 19 |
| Placeholders such as -999 kept out of the ranges | 25 of 26 | 4 of 26 |
| Record key found | 43 of 50 | 40 of 50 |

- The DCAT-AP file of qsv has no `@context`, so a reader finds no statement in it. qsv then reports no violation. The table counts its files after a context was added by hand.
- These tables were used before to improve the toolbox, so they favour it. A new set of tables is needed for a fair figure.
- In an invented table with faults, `qsv validate` accepted all 2,001 rows. Its rules come from the same data, so a wrong code becomes an allowed one.
- Field meanings are not part of this comparison. qsv takes them from a language model and is still ahead on coverage.

## What qsv has and the toolbox lacks

| In qsv | Decision |
|---|---|
| Share of filled values as a quality measurement | Later, with GeoDCAT-AP |
| Time step of the data | Later, with GeoDCAT-AP. qsv also gave steps such as `PT125271212S` |
| Repeated rows | Add, by shape and values together |
| Columns in a fixed order, such as start before end | Add, for dates |
| Placeholder position 0, 0 left out of the extent | Add as a check |
| Smallest distance, from the decimals of the coordinates | Leave out. It measures how numbers are written, not how the data was surveyed |
| Schedule guessed from the dates | Leave out. The author states it |
| More than 70 statistics for each column | Leave out. They do not help a reader of metadata |

No code is copied from qsv.

## Requirements

FR1 to FR5 were statements for GeoDCAT-AP 3. They are put aside, see [Not included](#not-included).

### In the list of records that break a rule

These run only when the author ticks the existing box.

- FR6. **Same feature twice:** another record has the same shape, with its heights and measures, and the same values in every field, apart from object IDs, global IDs, GUIDs, pictures and other fields that the tool does not read, editor tracking, the key and fields that the scan could take as a key: the name says number or ID and every value is different. In a layer of 100 records or more, a text field with another code of letters and digits in every record counts as well. The message says so. Tables without shapes are not checked, because equal rows are often right there, and neither are layers with more than 2,000,000 records.
- FR7. **Dates in the wrong order:** the end is before the start. Use only pairs that the field names state, such as `start_date` and `end_date` or `valid_from` and `valid_to`. Opened and closed are no pair, because a closed road opens again.
- FR8. **Point at 0, 0:** the point lies there, within the 0.00000001 that a geodatabase can add, although the box around all other points is farther away from it than its own size. With 100 other points or more, it is enough that the nearest one is farther away than a tenth of that size, because overseas places can put 0, 0 inside the box. A layer in degrees that spans more than 90 of them surrounds 0, 0. There it is enough that no other point lies within one degree or on the equator or the prime meridian, as the points of a regular grid do.
- FR9. Name the rule and the object ID, and never a value or a coordinate. Personal fields are compared for FR6 by a hash that is not kept or written.
- FR10. State FR7 as a fact and the other two as something to check.

### Found by the first comparison on unread tables

These change the usual output too.

- FR11. Hide French, Spanish, Portuguese, Italian, German and Dutch columns of first and family names, and a general word such as `nom` or `nombre` beside `prenom` or `apellidos` with the same beginning. Read aliases too.
- FR12. Take "Non renseign&eacute;", "n.c.", "Sin datos", "Keine Angabe", "undefined", "No data", "Not known", "Unknown", "Not recorded", "Not specified", "Not stated", the Arabic words for unknown, not specified and no data, and a lone sign such as "-" as no value. "Not available" stays a value, because a service can be that. Dates in 2999-12-31 and 3000-01-01 close a record that is still valid, like the year 9999.
- FR13. Do not hide `birth_order` and `birth_rate`. They are statistics.
- FR14. Hide Arabic labels that name one person or a number, contact or login of that person, in field names and aliases. A count or a kind of one thing stays visible, such as the number of owners or the type of owner, and so does the name of a school. A label that names a second thing, the condition of someone, a date, a total or a share is judged by the older rules. A word with two readings, such as teacher and landmark, is hidden only when the table is about schools.
- FR15. Name a key also when the field name is less certain, the label is Arabic or the values are codes of one form. This needs 100 records or more and a different value in each. A field with a certain name comes first. Such a key never links two tables.
- FR16. Do not hide values that only look personal: document numbers that start with a known short form such as `BLD` and end in a year, commercial register numbers that start with `CR` or `RC`, postal codes with four more digits in a postal field, the town, state, country or postal code of an address, OpenStreetMap numbers, page addresses that hold a time, and known phrases such as "Basic School". Other letters, words and digits stay hidden, because they can be an identity card, a telephone or a login.
- FR17. When no field was found that identifies each record, say below the heading of the layer that no field was recognized as the identifier of a record. Name its row number and global ID with their limits: the row number can change when the data is copied, and a copy keeps the global ID only when it is made to do so. Neither counts as a key. Say nothing for joined tables, more than 1,000,000 records or a filled personal field, because the key can be hidden there. Say nothing either beside a GUID field, which is not read, or when a likely key has a different value in each of fewer than 100 records.

## Trials

- Without the shape, 19 of the 70 tables seem to repeat records, up to 293 of 300. So FR6 needs the shape.
- Eight pairs of date fields were always, or all but once, in order. The one exception was a service after the last edit, which is no fault. So FR7 goes by names and not by what is usual.

## Cost

FR6 needs the shape of each record in the second read. That was not measured. The box is off by default.

## Acceptance

- An invented map with one fault for each new rule gives exactly those records, and none for a clean copy.
- With the box off, only FR11 to FR17 change the output, and the speed stays within [PERFORMANCE.md](../../PERFORMANCE.md).
- The comparison is run again on at least 15 tables that nobody has read before, with the same rules for both tools, and the result is reported even where qsv is better.
- The smoke test passes in ArcGIS Pro 3.8.

## Not included

The statements of GeoDCAT-AP 3: coordinate system, topic, vector or table, time step and share of filled values. They were built and passed the official shapes, and wait until the basic features are finished.

A key made of several fields: in the trial, one table offered 58 combinations and nothing in the data says which one is meant. Moving or deleting repeated features. Services and rasters.
