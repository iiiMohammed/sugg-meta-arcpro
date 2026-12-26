# Author guide

## Try a park survey

Make a copy of a project with a map named **Park**. Give the map, layers and tables distinct full names. Include a tree inventory and a visit table. For a first exercise, use synthetic data in a local file geodatabase. Open **Suggest Metadata**, pick an empty output folder and select **Park**.

| Form entry | Sample answer |
| --- | --- |
| Title | Public park inspection |
| What the data is and what it is for | Track canopy cover and plan tree inspections. |
| Owner | Parks inventory team |
| Update frequency | Quarterly |
| Classification | Public |
| Topic category | environment |
| Licence and terms of use | Credit the parks inventory team when reusing this survey. |
| Keywords (comma separated) | canopy, inspection |

Leave **Standard licence** blank for this example. For real data, supply authorized terms in one licence control only. The **AI use** default is **Not allowed**. To forbid scraping, bulk downloads and copies, tick **Prohibit scraping and copying**. The metadata then carries a warning. It does not block anyone, so also limit sharing and exports where you publish the data, and do not combine it with an open licence. The warning is part of the metadata in the project. A tool that builds other records from the saved JSON files may not repeat it, so also write the ban in the terms of use when you pass those files on. Use **More about the data** for lineage, limitations and a public team contact. Write your answers in English. Check them before running because spelling and language checks are limited.

## Define fields and reuse answers

1. To set installation defaults, copy the [example](../config/metadata-defaults.example.json) to `config/metadata-defaults.json`. Set `inspection_date` to the day of the site visit and check that `height_m` measures height in metres.
2. To override these for one output folder, add `metadata/defaults.json` under that folder. Defaults refer to fields by bare name. The last saved map answers take priority over both files. A new licence choice supersedes both lower priority licence controls.
3. Open **Fields**. **Field meanings** lists every field. **Units of measured fields** lists only number fields that can hold a measurement, so names, dates, codes and IDs are not there. If a number field is unclear, it is listed, and you can leave its unit empty. Check both tables. Saved edits use keys such as `Trees/height_m`. Suggestions use shared defaults or an unambiguous definition from another map in this folder, then an informative alias, then a field rule. A field rule builds the meaning from known words in the name, such as `insp_date` for "Date of the inspection", translates common French, Spanish, Portuguese, Italian, Dutch and German names, and recognizes published formats such as GTFS. It leaves the meaning empty when any part of the name is unknown. A name that is already plain English, such as `vehicle_color`, also stays empty in the form because only you can say what it means. Rules recognize some date roles, administrative names on layers with a place code, and a unit that the field name or alias states, such as `lengthkm` or `Depth (m)`. A unit that only the publisher knows, such as the scale of `TEMP`, stays empty for you to fill in. Confirm what each field actually measures. Only edited entries become map overrides.
4. Run the tool. Reopen the form with the same folder and map to confirm that your title and edits reload. Keep unrelated projects in separate folders. Avoid names that vary only by case. Back up older answers before conversion as unrecognized keys are dropped on save.

## Control the scan

Definition queries limit the scan. A selection alone does not. Joined data contributes joined rows. Extra field statistics are enabled by default. Turn them off under **Options** to skip that pass. **Check geometry** is optional and initially off. Check warnings and the profile for unavailable results.

Keep a record of the intended selection. Releasing a table reference in Pro 3.8 can clear its selection. The tool holds a reference to each selected table on a visited map, which can prolong a lock. Clear the selection and refresh the form for that map to release it. Check the selected IDs before edits and after reopening a project. A selection matching zero rows may reopen as no selection.

## Review the result

Use a writable project copy. A read-only project stops the run before the scan or any file replacements. The map and editable items receive project descriptions, credits, tags and use restrictions. Where possible, items inheriting source metadata switch to project-owned metadata. Check for skipped items and missing field definitions. Review the project before saving.

- The description opens with the purpose, what the map holds and the period it covers. The **Security and privacy** box shows the classification and the fields whose personal values are not shown. The values stay in the data itself, so check the fields before you share it.
- **On the map** gives the extent, the coordinate system and the geometry check. When a field such as `district_id` refers to a layer of polygons, the tool checks that each point lies in the polygon that it names. For a polygon it checks one point inside it. It also compares a field such as `area_km2` or `length_m` with the shape on the map. Lines are not placed, and layers on two datums are not compared.
- **Check these** lists what to look at: features outside their polygon, a stored size more than 5% from the drawn one, geometry problems, markers such as `-999` and a Public classification beside personal fields. It can have a good reason, such as clipped data.
- **Changed since the last run** compares the layer with the profile that this run replaces. A second run without changes removes the box.
- Each layer has one table. It shows the meaning in bold, the field name below it and the values beside it. The owner and terms of use come last and are kept when a long description is cut.
- A line below each table says where the meanings come from: the field names, the field aliases, a published standard, the shared defaults or the author. A meaning suggested from a name can be wrong, so check it.
- Values are shortened for reading: numbers to seven digits, dates without a time that was never stored, and a median only for measurements. The field type, the counts and the exact values stay in the profile.
- Coded fields show each stored code beside its label, such as `1 = Palm (12)`. Use the code when filtering the data. The table shows up to 25 codes. The profile keeps up to 250 for each field. A longer list is reported and left out.
- A domain without a code list, such as a range, appears with the field. When a domain depends on the subtype, a separate table lists the values for each subtype.
- Placeholders such as `-999`, `N/A` or the year 9999 are left out of ranges and values when the other values support it, and shown as `-999 means no value (11 records)`. The profile lists them under `missing`, and its `filled` still counts them. No median is reported for such a field. A doubtful one stays an ordinary value, so check unusual minimum and maximum values. The source rows never change.
- A field is shown as `Key: different for every record` when every row has a value, no value repeats and its name says that it identifies something. One field per table is marked. Row numbers such as `OBJECTID`, dates, measurements and personal fields are never marked. A key made of several fields is not detected, and a small or filtered table can look unique by chance, so check it. The profile stores it as `key`.
- `Refers to` states which table an identifying field belongs to, such as `Refers to region_id in Regions` for a field in Cities. The field must have the same name in both tables, or the layer must be named after it, such as `id` in Regions. The values must match and be unique in the main table. When two tables fit equally well, nothing is stated. Text and numbers are compared when the text holds plain numbers. The profile stores each link under `relationships`. Editions, backups and copies of one table are not linked to each other. A match is not proof of a relationship, so check it, above all when layer names are unusual or not in English.
- In the profile, `meaning` is the final definition of a field and `notes` lists skipped checks.
- Tags start with your keywords, then the area, topic, layer names, subtypes and places, up to 20. Enter the words your readers would search for. To carry the full metadata to a portal, share the whole map. Sharing a selection of layers keeps only the summary and tags from the Sharing pane. Check the item title after publishing, because it can take the service name, such as `Public_parks`, instead of the map title.
- Never type credentials, private contacts or signed URLs into the form. The host can retain parameters in project history.
- The tool screens field names, aliases, coded labels and values. Fields flagged as personal retain counts and field information while examples, ranges and detailed statistics are suppressed. Labels for people and their numbers include roles such as owner, tenant or inspector, `approved_by`, ID, tax and plate numbers. Values include Saudi and international telephone numbers, bank accounts and text such as `Contact: ...`. A plain `name` field is hidden only beside an identity number, birth date or login. This is a heuristic. A person's name in free text or under an unrelated field name can remain visible. Inspect free text, locations, identifiers, aliases and values before sharing. Original source spelling can appear in outputs.
- Use one writer at a time. Invalid answers or cancellation during profiling should leave existing files intact. Resolve inaccessible sources or invalid JSON before retrying. A failed replacement triggers an attempt to restore the pair. After an interruption, check both files and the project separately. Restore both backups and the project copy together to undo a run.

## Transfer a format 1 pair

Enable stable numeric layer and table IDs before preparing files for another application. Keep names and IDs unchanged. Under the selected output folder, transfer `metadata/Park.json` and `metadata/Park.profile.json` as a pair. The profile's `answers` property holds the SHA-256 of the exact answer bytes. Reformatting JSON or converting line endings changes this value. Regenerate the pair after edits to the map, data or answers, and have the receiving application validate the files before use.

A test line for the privacy check.
