# 005 · Ask for units only where they make sense

Status: Approved, 2026-12-24

The form stops asking for a unit of measurement when a field is a name.

- FR1. Show meanings and units in two tables. **Field meanings** lists every field. **Units of measured fields** lists only fields that can hold a measurement. Esri documents a read-only setting for a whole column of a table, not for one cell, so a single table would still show an empty unit beside each name.
- FR2. Never list text, dates or other fields that are not numbers. Leave out numbers that identify, count, rank or switch something, and coded fields, unless the name also states a quantity such as a diameter.
- FR3. When the name leaves doubt about a number field, list it. An unnecessary row is better than a hidden measurement.
- FR4. Always list a field that has a suggested or saved unit.
- FR5. Keep the answers file and format 1 unchanged. Put the new parameter last, so scripts that pass earlier parameters by position keep working. The **Field meanings** table now has three columns, so a script that fills it must drop the unit.
- FR6. Name the basis of a meaning from a defaults file "shared defaults" instead of "other map".
- FR7. Raise the tool version to 009.

## Acceptance

- On the open data benchmark, every field with a documented unit is listed.
- Old answers load, and a unit saved for a text field stays visible.
- The ArcGIS Pro smoke test checks both tables.

## Result

The benchmark lists 288 of 1,367 fields, including every field with a documented unit. The ArcGIS Pro 3.8 smoke test passed. It checks the rows of both tables, not how they look.

## Plan

1. Add `takes_unit` to `fieldrules.py`, next to the unit rules.
2. Split the table in `suggest_metadata.pyt` and join the two parts again when saving.
3. Test offline and in ArcGIS Pro, update the author guide, then retake the affected screenshots.
