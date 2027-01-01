# Implementation plan

Status: Approved, 2026-12-26

Start after specification 014 is merged. Deliver two pull requests, because the first is useful alone.

1. **Source definitions (FR1 to FR4).** Read them in `readers.py`, where ArcPy is used, and pass them on as one more text beside the alias. A count found them in only about 1% of public ArcGIS items, so do the second part first.
2. **Table, names and values (FR5 to FR12).** Add the rules to `meanings.py` and a separate module for the word list. The rules take the title, the names and the profile that already exists, so the rows are not read again.
3. Add tests with invented names for each rule, both accepted and refused, and for a definition that names a person.
4. Update the author guide, provenance, `SECURITY.md`, the loader and the packager.
5. Compare with qsv on unseen tables.
6. Run the verify steps, a format 1 exporter and the licensed smoke test.
