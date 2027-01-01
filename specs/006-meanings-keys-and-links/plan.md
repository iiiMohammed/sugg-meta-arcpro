# Implementation plan

Status: Approved, 2026-12-23

This work builds on the unit rules of specification 005.

1. **Meanings.** Add `glossary.py` for the word lists and standards, and `meanings.py` for the rules. Record the source of each standard. Connect them in `fieldrules.py`, and show the new bases in the form.
2. **Keys.** Track repeated values in the single scan in `mdgen.py`. Release the memory at the first repeat.
3. **Links.** Compare the values of shared field names after all tables are read, then discard them. Show the key and the links in the description.
4. Add both new properties to `profile.py`, the new modules to the loader and package list, and raise the tool version.
5. Correct the seven known mistakes, then collect a new blind sample and score it once.
6. Add tests, update the author guide, save the new baseline, and run a format 1 exporter and the licensed smoke test.
7. Add Arabic field names and a large table to the test data.

Deliver steps 1 to 3 as separate pull requests, so each can be reviewed and reverted alone. Saved answers need no conversion.
