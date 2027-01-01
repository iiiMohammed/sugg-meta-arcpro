# Implementation plan

Status: Approved, 2026-12-26

1. Write the text and the boxes in `mdgen.py`, from facts that the scan already has.
2. Add `shapes.py`, which compares plain coordinates without ArcGIS. Sort the edges of each polygon into bands, so that a point meets only a few of them.
3. Read the shapes again in `readers.py` once the links are known. Hold the polygons of one layer at a time. Skip layers that have nothing to compare.
4. Compare the new layers with the replaced profile in `profile.py`. Results of steps 3 and 4 stay out of the profile, so format 1 is unchanged.
5. Add the module to the loader and the package list, test each step offline and add shapes in two coordinate systems to the smoke test.
