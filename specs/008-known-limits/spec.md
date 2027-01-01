# 008 · State the known limits in the README

Status: Approved, 2026-12-25

A person outside the project can decide whether the toolbox fits their data before installing it.

- FR1. State in the README that personal data can remain visible and that every output needs a review.
- FR2. State which data is unsupported or untested: imagery, Arabic field names, enterprise geodatabases, query layers and measures. State that links between tables need a check.
- FR3. State the tested ArcGIS Pro version and the trust question that can appear when a toolbox is added.
- FR4. Give a figure only when an earlier specification records it.

## Checklist

- [x] Run the profiler offline on a table with Arabic field names, aliases and values, all invented.
- [x] Run the form offline on a map with a raster layer beside a table, and on a map with only a raster layer.
- [ ] Repeat both in ArcGIS Pro.

The toolbox code does not change. Spec 011 adds a warning for skipped layers.
