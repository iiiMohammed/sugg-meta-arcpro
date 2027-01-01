# 010 · Write metadata that people like to read

Status: Approved, 2026-12-26. Three designs were compared in ArcGIS Pro, and this is the chosen one.

A person who opens the metadata should understand each layer without knowing ArcGIS terms or how the tool works.

## Requirements

- FR1. Open the map description with the purpose, the number and names of the layers and the period covered. Move the owner and terms of use to the end. Never cut them at the size limit.
- FR2. Describe each layer on one line: how many features or records, the owner and the share of values that are filled, without markers such as -999. Round the share down, so that one gap never reads as 100%.
- FR3. Give each layer one table with two columns. The first holds the meaning in bold with the field name below it. The second holds the values, one short line for each statement.
- FR4. Use only elements and styles that Esri's published HTML sanitizer keeps. When a style is removed, the text must still read well. Drop the cell styles first when a description is too long. Close every element, line breaks included, because ArcGIS Pro shows the raw markup of a description that is not well formed. Leave out tables before the short texts, so that a long table never hides a warning.
- FR5. Say once below the table, in words, where the meanings come from. The profile keeps `basis` for each field.
- FR6. Write a date without a time when none is stored, a year without a thousands separator and a stored decimal without rounding noise.
- FR7. Give a median only for measurements, never for a code, a key, a year or a coordinate. Leave outliers and the number of distinct measurements to the profile.
- FR8. State how many records are empty only when some are.
- FR9. When a name ends in a unit, take the meaning from the rest: "Building height" for `bldg_height_m`. Do so only when the rest names a quantity, because `hh_km2` counts households for each km². A name that is already plain English still counts as unexplained. This also works for translated names with a clear unit, such as `hauteur_cm`. A bare `m` counts as a unit only beside an English word, because it can also mean male.
- FR10. Do not ask for a unit when a published standard defines the field as something without one, such as `wheelchair_boarding` in GTFS. Keep asking when the publisher chooses the unit, as for `shape_dist_traveled`.
- FR11. Keep format 1 unchanged, apart from one more message in `notes`. Existing answers files stay valid. Raise the tool version to 014.

### Boxes

- FR12. **Security and privacy.** At the top of the map description and of each layer's own metadata, state the classification and the fields whose personal values are not shown. When none are found, say that the check can miss some. Never call a layer free of personal data.
- FR18. Let the author forbid scraping and copying with one checkbox, **Prohibit scraping and copying**. It starts unticked, because the tool also describes open data. When it is ticked, write a warning in this box and in the use limitations. The warning asks and informs. It blocks nobody, so it claims no protection or monitoring. Warn the author when a standard open licence is chosen beside it. The answers file gains the key `prohibit_copying`, so the choice comes back on the next run. A consumer of the two JSON files must read this key to repeat the warning.
- FR13. **On the map.** State the extent in degrees, the coordinate system and the geometry check. When a field refers to a layer of polygons, say whether every point is inside the polygon that it names. Use the label point of a polygon. Leave lines out, because a road can cross many districts. Say nothing when most features are outside: a bus stop can name a school without standing inside it. Compare the first 20,000 points or the first 2,000 polygons, and state how many when that is not all.
- FR14. When a field states the area or length of the whole shape in a known unit, compare it with the geodesic size of the shape. A difference of up to 5%, or of the rounding of the stored number, is a match. Leave fields such as `floor_area_m2` or `depth_m` alone. Say nothing when most rows differ, because the field then more likely describes something else. A column in the wrong unit stays unnoticed for the same reason. Compare the first 2,000 rows of a layer, because a geodesic size takes time, and state how many were compared.
- FR15. **Check these.** List what a person should look at: a Public classification beside personal fields, features outside their polygon, sizes that differ, geometry problems, missing shapes and markers such as -999. Show no box when there is nothing to check.
- FR16. **Changed since the last run.** Compare with the profile that the run replaces: the number of rows, new and removed fields and changed types. Leave the number out for a filtered layer, because another filter also changes it. Show no box without a difference. Never repeat private text from an edited profile.
- FR17. When shapes cannot be compared, state nothing about them and add a note to the profile. This applies to an unknown coordinate system, two datums, a link to a layer with more than 2,000 polygons or a million corners or a failed read. Polygons with curves are left out of the comparison.

## Limits

- A difference is a reason to look, not proof of an error. Data that was clipped or simplified differs from its stored area.
- The changes describe the last run only. A second run without changes removes the box.
- A border is accepted up to one metre away.

## Acceptance

- The benchmark gets no worse, and a format 1 exporter gives the same output except for added meanings.
- The ArcGIS Pro smoke test passes, including shapes in two coordinate systems, and the result is looked at there.
- A layer without a link to polygons and without a stored size is read no more often than before.
