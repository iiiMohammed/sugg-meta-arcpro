# 003 · Open data benchmark

Status: Approved, 2026-12-23

A maintainer can measure whether a change makes the suggested metadata better or worse on real open GIS data.

- FR1. Take small samples from many public GIS sites, chosen to cover different formats, geometry types, languages, domains and field naming styles.
- FR2. Freeze the samples in one snapshot. Keep it outside Git and identify it by SHA-256. Record the address and terms of each source.
- FR3. Write the expected answers from the publishers' documentation: personal fields, meanings, units, date roles, missing value markers, codes, keys and links between tables.
- FR4. Score the current toolbox offline without ArcPy. Report each check, name every failing field, and return an error when an item that passed in the baseline fails.
- FR5. Replace values that identify people before a sample is stored. Do not add dependencies or network access to the toolbox.

## Acceptance

The same revision and snapshot give the same result. A changed snapshot, a misspelled field and a marker that does not occur are reported. A crash counts as a failure. The scorer passes its own tests with invented data.

## Plan and checklist

- [x] Collect samples, disguise people and freeze the snapshot.
- [x] Write the expected answers and the scorer.
- [x] Record the first baseline.
- [x] Add national, regional and humanitarian portals.
- [ ] Add the Saudi open data portal and OpenStreetMap. Both closed the connection.
- [ ] Load the snapshot in a licensed ArcGIS Pro session to include the ArcPy readers.
