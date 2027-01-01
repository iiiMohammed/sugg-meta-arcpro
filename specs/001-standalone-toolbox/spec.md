# 001 · Standalone metadata authoring

Status: Approved, 2026-12-22

A map author can open one Python toolbox in ArcGIS Pro and write metadata without a deployment repository, portal sign-in or network service.

- FR1. Offer only Suggest Metadata. Choose a map and any local output folder. Load organization defaults, folder defaults and saved answers in increasing order of priority. Allow review of proposed field meanings.
- FR2. Profile feature layers and standalone tables offline, respect definition queries, ignore and restore selections, and retain optional statistics and geometry checks. Preserve the provenance of field suggestions and checks.
- FR3. Write English metadata to the map and editable layer and table metadata. Keep original source data intact. Exclude values, ranges and statistics for detected personal fields. All tracked files, generated prose and prompts use English.
- FR4. Save reusable answers and a format 1 profile in metadata/<map>.json and metadata/<map>.profile.json. Preserve the answer digest, full layer names and service IDs for existing consumers.
- FR5. Incomplete answers, cancellation or an unreadable layer must stop the run before replacing saved outputs. Reject ambiguous layer names and map names that cannot safely identify an output file. Explain the problem in English.

Publishing, service promotion and production of release-specific ISO and GeoCroissant files remain in the separate release workflow. [Spec 012](../012-standard-files/spec.md) adds optional DCAT-AP and Croissant files to this toolbox.

## Acceptance

Run on a temporary map containing a feature layer and a standalone table. Check item metadata, the two saved JSON files, personal field suppression and selection restoration. Validate the files with a format 1 consumer. Repeat without changing the defaults to check that saved answers are reused. Exercise cancellation and invalid answers offline.

## Release verification cases

- Treat a zero-match selection separately from no selection. Compare source schema, rows, geometry and dataset metadata before and after profiling and a full rerun.
- Treat standard and custom terms as a single defaults choice. Reject conflicting terms, invalid selections, malformed defaults or answers, signed links, and map names that collide on case-insensitive filesystems.
- Suppress detected identifiers in embedded text, tracking fields, aliases and coded labels. Avoid exposing absolute paths or raw data access errors in messages. Restore the original geoprocessing logging and cancellation settings.
- Suppress fields labelled with a person's role, name or number in English or Arabic, international telephone numbers, checksum-valid bank accounts and labelled people in text. Hide a plain name field beside an identity number, birth date or login. Keep place names, counts, categories, dates, coordinates, GUIDs, large measured quantities and asset codes visible.
- Check for cancellation after staging and before replacing either file. Restore the previous pair on a failed replacement. Confirm format 1 digests with the saved bytes.
- Verify the package from a clean directory using a committed allow-list. Both review and distribution archives require a software licence. Review builds are internal only.
- A temporary table reference must not widen the user's selection when released. Compare selected object IDs and visible rows for no selection, a zero-match selection, one match and multiple matches. A warning does not satisfy this requirement.
- Recheck cancellation at each file replacement and before changing project metadata. Reject personal values in field descriptions, units and general answers. Only the explicit contact field accepts a public team contact. Credentials are never allowed.
- Stop before profiling if the current project is read-only. Reject inherited source metadata writes when switching to project metadata fails. Exclude nonfinite measurements from summary statistics.
- Package source and runtime separately. A distribution build needs the licence digest. Keep development tooling out of both archives.

## Software licensing

- Use Apache-2.0 for the standalone project code and its new tests. Preserve the terms of separately licensed development tooling and keep it out of product archives.
- Use original examples and tests. Do not ship provider text or third-party data.
- Both archives must contain the official licence text. The software licence does not change the licence assigned to a dataset.
