# 015 · List the records that break the rules of the data

Status: Approved, 2026-12-26

The author ticks one box and gets a list of the records whose values break the rules that the geodatabase already holds, with the object ID of each record and without its value.

## Problem

The goal is to bring the strengths of [qsv](https://github.com/dathere/qsv) to a tool made for ArcGIS. qsv has some 80 commands. Most of them edit or convert CSV files, and ArcGIS Pro already does that. These describe or check data:

| qsv | Here today |
|---|---|
| `profile`: DCAT-AP 3 and Croissant 1.1 | Built in [spec 012](../012-standard-files/spec.md), also for several linked layers |
| `stats`, `frequency`, `denull` | Built: ranges, counts, codes and placeholders such as `-999` |
| `describegpt`: field meanings from a language model | Built from rules, without a model ([013](../013-context-and-source-descriptions/spec.md), [014](../014-larger-dictionary/spec.md)). qsv still explains more fields |
| `validate`: the records that break a schema | **Missing** |

qsv needs a schema file for `validate`. A geodatabase already holds the rules: coded values, allowed ranges and subtypes. The toolbox reads them, but only to describe the fields.

A trial on 200,000 invented hydrants shows the gap. Four records held a material code that is not in the domain, and five a pressure of 900 where 0 to 50 is allowed. The metadata wrote `9 = no label (4)` and `0 to 900`, and its **Check these** box stayed empty.

ArcGIS Pro finds such records with its [Domain](https://pro.arcgis.com/en/pro-app/3.6/help/data/validating-data/domain.htm) and [Subtype](https://pro.arcgis.com/en/pro-app/3.6/help/data/validating-data/subtype.htm) checks, which need a Data Reviewer licence.

## Requirements

### On every run, without reading the data again

- FR1. Add a line to **Check these** when a field holds codes that its domain and subtypes do not list, with the number of records. When the codes differ by subtype, add it only if every record has a subtype that exists, because the scan cannot tell which record holds the value.
- FR2. Add a line when the lowest or highest value of a field is outside its range domain. The scan keeps no count for this, so the line gives none. A range that differs by subtype is left to the full check.

### When the author ticks **List records that break a rule**

- FR3. The box is under **Options** and off by default. When it is on, read each layer once more, with only the fields that have a rule. When it is off, write no new file and add nothing to the profile.
- FR4. Check these rules:

| Rule | A record breaks it when |
|---|---|
| Code | The value is not in the coded domain of the field |
| Range | The value is outside the range domain |
| Subtype | The subtype code does not exist, or the value breaks the domain that this subtype gives the field |
| Link | The value is not in the table that the field refers to |
| Repeated key | Another record has the same value in the field that identifies the records of its own table |

When a subtype gives a field no domain, its records are not checked. When all subtypes give the same domain, it holds for every record. In a joined layer the subtypes of the second table are not known, so the domains of its fields are not checked.

A link is stated only when the field it refers to has no repeated value. So the last rule looks at a field that is named after its own table, such as `region_id` in Regions, holds almost every value once and repeats a few.

- FR5. Write `metadata/<map>.checks.csv` with one row for each break: layer, object ID, field and rule. The author can add it to the map and join it to the layer. List at most 10,000 records for each field and rule, count all of them, and say when the list is cut.
- FR6. Put the counts in **Check these**, in the messages of the run and in the profile. State them as facts for the first three rules. The links are suggestions, so say "check" for the last two.
- FR7. Never write a value that breaks a rule. Do not check fields flagged as personal, and say how many were left out.
- FR8. An empty value or a confirmed placeholder breaks no rule. The metadata already counts both.
- FR9. Read the same records as the profile, so a definition query applies and a selection does not.
- FR10. Do not check a link when a definition query hides part of the other table, a join or its own SQL query. Say so in the notes. No link is stated to a table with more than 1,000,000 keys.
- FR11. For a joined layer or a query layer, give the counts and no list, because their object IDs may not lead back to a record. Do the same when the object ID is itself a personal number, because a database can use a column such as `national_id` for it. Screen its name, alias, definition and values like those of a field.
- FR12. When a layer cannot be checked, say so and finish the run. Never show "no breaks" for a check that did not run.
- FR13. Replace the list together with the other files, with the same rollback. Never replace a file that the toolbox did not write. When the box is off and an old list exists, warn that it was not updated.
- FR14. Write the list so that Excel shows Arabic names and runs no formula from a layer or field name.
- FR15. Read the limits of a date range as ArcGIS Pro gives them, such as `1/1/2020`. Never guess the order of day and month. When no limit of any date range in the geodatabase shows it, such as `12/31/2030` does, the rule is not checked and says so. Do the same when a year looks like one of another calendar, such as 1441 or 2563. The limits then stay as they are.

## Compatibility

`format` stays 1. A layer gets `rule_checks` in the profile only when the box is on: one entry for each rule, with its count or the reason why it was not checked. The ending `.checks.csv` keeps the list apart from the `*.json` answers that the tool reads from the same folder. Source rows are never changed.

## Cost

On the 200,000 hydrants the normal scan took 0.24 s and three rules took 0.07 s more, both without ArcPy. Reading the rows again through ArcPy was not measured. It is the larger part, and the reason why the box is off by default.

## Acceptance

- An invented map with one record for each rule gives exactly those object IDs, and none for a clean copy.
- No value that breaks a rule, and no value of a personal field, is in the list, the profile, the metadata or the messages beyond what they show today.
- With the box off, the only change in the outputs is the lines of FR1 and FR2. Two cases differ. The limits of a date range are written as dates, and a single-precision code that the domain lists and that looks like a placeholder, such as -99.9, counts as a value and no longer as missing.
- A cancel or a failure leaves the old list as it was.
- Without the box, the speed stays within the targets in [PERFORMANCE.md](../../PERFORMANCE.md).
- A format 1 exporter accepts the new profile and ignores the list.
- The smoke test passes in ArcGIS Pro 3.8 with a coded domain, a range domain and subtypes.

## Not measured

How often public layers break their own domains. ArcGIS Online services were not reached in the tests.

## Out of scope

Correcting data, selecting records in the map, the author's own rules, attribute rules and contingent values, rules between layers on the map, and quality scores in the DCAT-AP file. The place and size comparisons keep their present form.
