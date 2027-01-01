# Implementation plan

Status: Follows the approved specification, 2026-12-23

1. Read domain objects and subtypes once per layer in `readers.py`. Compare each field's domain across subtypes. Pass plain dictionaries to the text and profile code, so both stay testable without ArcPy.
2. Build codes, domain text, the subtype table, tags and portal HTML in `mdgen.py`. Screen codes, labels, domain names and limits before output.
3. Extend the allow-lists in `profile.py`. Save the final meaning, known notes and visible subtypes. Keep format 1 and its existing keys.
4. Check the title characters in the form. Raise the tool version to 007.
5. Test offline, against a format 1 exporter and against Esri's HTML sanitizer. Extend the ArcGIS Pro smoke test with two subtypes and two domains.
6. Roll back by restoring version 006. Existing answers need no conversion.
