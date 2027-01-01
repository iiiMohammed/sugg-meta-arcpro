# Implementation plan

Status: Approved, 2026-12-26

1. **Lines without another read (FR1, FR2).** Add them to `check_box` in `mdgen.py`, from the codes and ranges that the scan already keeps. Leave out range domains that differ by subtype, because the scan does not know which record has which subtype.
2. **Rules (FR4, FR8).** Add `src/metadata_author/checks.py` without ArcPy. It turns the domains, subtypes and links into tests, takes rows that start with the object ID, and returns the counts and the list. Compare single-precision numbers with six digits, so that a stored 0.1 is not outside a limit of 0.1.
3. **Second read (FR3, FR9 to FR12).** Add one function to `readers.py` that uses the same view as the scan. Run it after the links are known. Keep the keys of the linked tables from the scan, so that no table is read a third time.
4. **Form and file (FR5 to FR7, FR13, FR14).** Add the checkbox at the end of the parameter list, so that scripts that pass parameters by position still work. Extend `_publish` to text files and add the ownership check for the list.
5. Add the module to the loader and the package list. Update the README, the author guide and `SECURITY.md`.
6. Test each rule offline with accepted and refused values, empty values, placeholders, Arabic names, a personal field, a selection, a definition query, a cancel and a rollback. Extend the smoke test.
7. Run the verify steps, the speed benchmark before and after, a format 1 exporter and the licensed smoke test.
8. Get the independent review, and the attempt to break it, because the change replaces files.

Deliver everything in one pull request, because the full check replaces the lines of step 1.
