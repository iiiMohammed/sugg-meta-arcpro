# Implementation plan

Status: Approved, 2026-12-23

1. Add `missing.py` with the placeholder list and the evidence rules. It needs no ArcPy.
2. In `mdgen.py`, count possible placeholders apart during the single scan. Decide after the last row, compare the fields of the table, then return refused ones to the ordinary values. Do the check only for values not already in the small histogram if that meets the speed limit.
3. In `fieldrules.py`, replace the list of endings with the unit rules. Pass the other field names of the table, so the form and the final run suggest the same unit.
4. In `readers.py`, skip the median and outliers for a field with a placeholder, and correct its distinct count.
5. Add `missing` to the allow-list in `profile.py` and to the keys removed from personal fields. Add the new module to the toolbox loader and the package list.
6. Add tests, update the author guide, and raise the tool version to 008.
7. Run the offline suite, the benchmark, a format 1 exporter and the licensed smoke test. Add missing unit answers to `expected.json` only from the publisher's documentation, then save the new baseline.
8. Roll back by restoring version 007. Saved answers need no conversion.
