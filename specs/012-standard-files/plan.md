# Plan

Status: Approved, 2026-12-26

1. Add `src/metadata_author/standards.py` without ArcPy. It takes the answers, the profile and the download facts, and returns each document or the list of missing entries. Keep the code lists and type names in tables at the top of the file.
2. Hash local files in blocks, with the existing cancel check between blocks.
3. Add the checkbox and the **Standard files** entries at the end of the parameter list, so that scripts that pass parameters by position still work.
4. Extend `_publish` to four files, including the removal in FR8, with the same rollback.
5. Add the new module to the package list. Update the README, the author guide, `PRODUCT.md`, `SECURITY.md` and the sentence in spec 001.
6. Test offline with invented data. Run `pyshacl` and `mlcroissant` when they are installed, and skip those two tests otherwise.
7. Check the EU theme codes against the official list. Run a format 1 exporter on a new pair and the smoke test in ArcGIS Pro.
8. Get the independent review, and the attempt to break it, because the change replaces and removes files.
