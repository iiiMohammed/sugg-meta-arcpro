# Implementation plan

Status: Approved, 2026-12-26

1. Extend `glossary.py` and the context rules in `meanings.py`.
2. Add `arabic.py`. Connect it in `meanings.py` for names and in `fieldrules.py` for aliases.
3. Add the module to the loader in `suggest_metadata.pyt`, the packager and the package test. Raise the tool version.
4. Add tests with invented names for each rule, both accepted and refused. Write Arabic letters as escapes.
5. Collect a third unseen sample, read it once and record the result here.
6. Update the author guide, the known limits and `SECURITY.md` where they name what is hidden. Save the new benchmark baseline.
7. Run the verify steps, a format 1 exporter and the licensed smoke test.

Deliver it as one pull request. Saved answers need no conversion.
