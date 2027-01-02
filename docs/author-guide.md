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
3. Open **Fields**. **Field meanings** lists every field. **Units of measured fields** lists only number fields that can hold a measurement, so names, dates, codes and IDs are not there. If a number field is unclear, it is listed, and you can leave its unit empty. Check both tables. Saved edits use keys such as `Trees/height_m`. Suggestions use shared defaults or an unambiguous definition from another map in this folder, then the definition of the field in the metadata of the source dataset, then an informative alias, then a field rule. A field rule builds the meaning from known words in the name, such as `insp_date` for "Date of the inspection", translates common French, Spanish, Portuguese, Italian, Dutch and German names and Arabic names and aliases (an Arabic alias on an English field name counts as your description and wins, unless the name has one fixed meaning, settles which sense an Arabic word has, or shares nothing with an alias of one word), and recognizes published formats such as GTFS. The other columns and the layer name can help: `status` in a layer named Traffic signals is "Status of the traffic signal", and `oct_17` beside other months is "Value for October 2017". It leaves the meaning empty when any part of the name is unknown. A name that is already plain English, such as `vehicle_color`, also stays empty in the form because only you can say what it means. Rules recognize some date roles, administrative names on layers with a place code, and a unit that the field name or alias states, such as `lengthkm` or `Depth (m)`. A unit that only the publisher knows, such as the scale of `TEMP`, stays empty for you to fill in. Confirm what each field actually measures. Only edited entries become map overrides.
4. Run the tool. Reopen the form with the same folder and map to confirm that your title and edits reload. Keep unrelated projects in separate folders. Avoid names that vary only by case. Back up older answers before conversion as unrecognized keys are dropped on save.

## Ask an AI model for meanings

This step is optional. **Suggest Metadata** works without it and never contacts a service.

1. Open **Suggest Meanings with AI** and choose the same folder and map.
2. Enter the address of a service that speaks the OpenAI protocol and the name of a model. For a model on this computer with Ollama, the address is `http://localhost:11434/v1`. Any other address must begin with `https`. Enter a token if the service needs one. The tool does not save it, so type it again for each run, also when you open the form from the history. ArcGIS Pro keeps the address and the model in the history of the project.
3. Run the tool. It sends nothing. Its messages show the whole text that would be sent: the instructions and, for each table, the name, alias and type of the fields. Fields that look personal, and fields that already have a meaning from a person, are left out.
4. Read the names. Clear **Include the names of the layers** if a layer name must not leave your computer. Then tick **Send this list** and run again. If the list, the address or the model has changed, the tool shows the new list and sends nothing.
5. Open **Suggest Metadata** again. Under **Fields**, **AI suggestions, not reviewed** lists each suggestion that differs from the current meaning. Tick the right ones and run. A meaning that you typed is never replaced. To change an accepted one later, edit it under **Field meanings**.

The suggestions are kept in `metadata/<map name>.suggestions`. You can delete this file while the form of **Suggest Metadata** is closed. The meanings that you accepted stay in your answers, with their origin. A suggestion disappears when the alias or type of its field changes.

A model can be wrong and sound sure. Compare each suggestion with the data before you tick it. Watch for a detail that the alias does not hold, and for a short form that was read wrongly.

The tool is experimental. In a blind test on 2027-01-02 with 22 public layers and the model qwen3.8-27b, two other models judged the meanings of 378 fields and a third settled their differences:

| | Right | Wrong, of the meanings shown | Empty |
|---|---|---|---|
| Suggest Metadata alone | 84.4% | 3.9% | 12.2% |
| With every AI suggestion accepted unread | 95.5% | 4.0% | 0.3% |

On the layers with Arabic or Persian aliases, right rose from 75.3% to 95.4%. The goal for wrong meanings is at most 2%. Another model or other data can give other figures.

## Control the scan

Definition queries limit the scan. A selection alone does not. Joined data contributes joined rows. Extra field statistics are enabled by default. Turn them off under **Options** to skip that pass. **Check geometry** is optional and initially off. ArcGIS cannot run it on versioned layers of an enterprise geodatabase, nor on `ST_Geometry` in Oracle. A layer from an enterprise geodatabase carries the database and the owner in its name. Rename it in the map when the metadata should not show them. Fields named `AREA`, `LEN` and a few others keep them in any case, because ArcGIS lists these fields by their full name. Check warnings and the profile for unavailable results.

Keep a record of the intended selection. Releasing a table reference in Pro 3.8 can clear its selection. The tool holds a reference to each selected table on a visited map, which can prolong a lock. Clear the selection and refresh the form for that map to release it. Check the selected IDs before edits and after reopening a project. A selection matching zero rows may reopen as no selection.

## Review the result

Use a writable project copy. A read-only project stops the run before the scan or any file replacements. The map and editable items receive project descriptions, credits, tags and use restrictions. Where possible, items inheriting source metadata switch to project-owned metadata. Check for skipped items and missing field definitions. Review the project before saving.

- The description opens with the purpose, what the map holds and the period it covers. The **Security and privacy** box shows the classification and the fields whose personal values are not shown. The values stay in the data itself, so check the fields before you share it.
- **On the map** gives the extent, the coordinate system and the geometry check. When a field such as `district_id` refers to a layer of polygons, the tool checks that each point lies in the polygon that it names. For a polygon it checks one point inside it. It also compares a field such as `area_km2` or `length_m` with the shape on the map. Lines are not placed, and layers on two datums are not compared.
- **Check these** lists what to look at: features outside their polygon, a stored size more than 5% from the drawn one, geometry problems, records that break a domain, markers such as `-999` and a Public classification beside personal fields. It can have a good reason, such as clipped data.
- **Changed since the last run** compares the layer with the profile that this run replaces. A second run without changes removes the box.
- Each layer has one table. It shows the meaning in bold, the field name below it and the values beside it. The owner and terms of use come last and are kept when a long description is cut.
- An alias in another script, such as an Arabic description of the field, stands below the field name as "Label in the source". It shows what the English meaning leaves out. It is left out for a personal field, and when it holds a web or email address, a path, a telephone number or the name of a person that the rules recognize.
- A field definition in the metadata of a source dataset becomes the meaning when it is in English and says more than the name. A long one is cut after a whole sentence. The tool does not ask a service for its metadata, because that needs another request to its server. In a joined layer only the fields of the first table get definitions.
- **An empty meaning is on purpose.** Some Arabic words have two readings, such as the word for a center and a district, or for a plate and a panel. They get a meaning only when the field name supports one. The same goes for a cut name, an unexplained short form and an alias in a language other than English or Arabic. The values can also refuse a meaning: a link without an address, a completion above 100%, or a year of construction that is 3. An alias such as `Field`, or one that is a path in a database, gives none either, and neither does an alias that begins with a count, a share or an area that the tool cannot read. When the name and the Arabic alias give different kinds of value, such as a count and a date, and the values fit both, **Check these** names the field. Two different words for one thing are not reported.
- A line below each table says where the meanings come from: the field names, the values, the layer name, the field aliases, the metadata of the source, a published standard, the shared defaults or the author. A meaning suggested from a name can be wrong, so check it. The values only tell the tool that a field is a web link or a yes or no field. That part appears after a run and not in the form.
- **Values are shown only for fields that are known to be harmless.** These are coded fields and subtypes, yes or no fields, and fields whose name, alias and meaning hold only words from a short list of categories, places, measurements and events. Every other field shows its type, how many values are filled, how many different values it has and the words "Values not shown". An ordinary word outside the list hides the values, so many harmless fields are hidden too. A word in a field name that the tool does not know, such as a short form, does not, when the alias or the meaning is clear. A definition in the source that the tool cannot read hides them too. A meaning from the shared defaults or from another map never shows values. In a layer with a personal field, and in one with a layer or joined table named for people such as Employees, only coded and yes or no fields show values, and the period that the data covers is left out, because a date or an amount beside a person is about that person. A value outside the declared codes is not shown either. The same holds for both JSON files, DCAT-AP and Croissant. Meanings, keys and links still use the values while the tool runs.
- To show the values of such a field, open **Fields** and tick it under **Show the values of these fields**. Read its values first. The form shows a warning with the ticked fields, because the tool cannot tell whether values name people. Every later run repeats it, and the **Security and privacy** box says that you chose to show the values. The tick is saved with the answers of this map. It lapses when the type or the alias of the field changes, and shared defaults cannot set it. A personal field has no tick.
- A field called a name that stores whole numbers reads `Code for the governorate (the source has no list of the codes)`. Add a coded domain to show what each number stands for.
- The run names the fields without a meaning, and apart from them those whose meaning only repeats the field name.
- Values are shortened for reading: numbers to seven digits, dates without a time that was never stored, and a median only for measurements. The field type, the counts and the exact values stay in the profile.
- Coded fields show each stored code beside its label, such as `1 = Palm (12)`. Use the code when filtering the data. The table shows up to 25 codes. The profile keeps up to 250 for each field. A longer list is reported and left out.
- A domain without a code list, such as a range, appears with the field. When a domain depends on the subtype, a separate table lists the values for each subtype.
- Placeholders such as `-999`, `N/A`, `Not known`, `No data` or the year 9999 are left out of ranges and values when the other values support it, and shown as `-999 means no value (11 records)`. The profile lists them under `missing`, and its `filled` still counts them. No median is reported for such a field. A doubtful one stays an ordinary value, so check unusual minimum and maximum values. The source rows never change.
- A field is shown as `Key: different for every record` when every row has a value, no value repeats and its name says that it identifies something. In a table of 100 records or more, a field with a less certain name, an Arabic label or codes of one form, such as `WH-Q18-005`, counts as well. The number of a feature, such as `DISTRICTNO` or `STREET_CODE`, counts too. One field per table is marked. Row numbers such as `OBJECTID`, dates, measurements and personal fields are never marked. A key made of several fields is not detected, and a small or filtered table can look unique by chance, so check it. The profile stores it as `key`. A layer without such a field says so under its heading and names its row number and global ID with their limits. It says nothing beside a GUID field, which the tool does not read, or when a small table has a field that could be the key.
- When no key is found, the description says so and adds that it may need more than one field. The row number of a publisher, such as `stat_objid`, and the number of a decision are never the key. When a personal field has another value in each record, the text names it and says that its values are hidden. The profile does not mark it.
- `Refers to` states which table an identifying field belongs to, such as `Refers to region_id in Regions` for a field in Cities. The field must have the same name in both tables, or the layer must be named after it, such as `id` in Regions. The values must match and be unique in the main table. When two tables fit equally well, nothing is stated. Text and numbers are compared when the text holds plain numbers. The profile stores each link under `relationships`. Editions, backups and copies of one table are not linked to each other. A match is not proof of a relationship, so check it, above all when layer names are unusual or not in English.
- In the profile, `meaning` is the final definition of a field and `notes` lists skipped checks.
- Tags start with your keywords, then the area, topic, layer names, subtypes and places, up to 20. Enter the words your readers would search for. To carry the full metadata to a portal, share the whole map. Sharing a selection of layers keeps only the summary and tags from the Sharing pane. Check the item title after publishing, because it can take the service name, such as `Public_parks`, instead of the map title.
- Never type credentials, private contacts or signed URLs into the form. The host can retain parameters in project history.
- The tool screens field names, aliases, coded labels and values. Fields flagged as personal retain counts and field information while examples, ranges and detailed statistics are suppressed. Labels for people and their numbers include roles such as owner, tenant or inspector, `approved_by`, ID, tax and plate numbers, also as Arabic names and aliases. Values include Saudi and international telephone numbers, bank accounts and text such as `Contact: ...`. A plain `name` field is hidden only beside an identity number, birth date or login, beside a field for the other half of the name, such as `vorname`, or in a layer whose name ends in a common word for people, such as Volunteers. A definition in the source that points to a person also hides the values. This is a heuristic. A person's name can remain visible in a field that you tick, or in one whose name says that it holds a category or a place. Inspect locations, identifiers, aliases and values before sharing. Original source spelling can appear in outputs.
- Use one writer at a time. If another run changed the saved answers after you opened the form, or you refreshed the toolbox, the tool stops: copy what you typed and open it again. Invalid answers or cancellation during profiling should leave existing files intact. Resolve inaccessible sources or invalid JSON before retrying. A failed replacement triggers an attempt to restore the pair. After an interruption, check both files and the project separately. Restore both backups and the project copy together to undo a run.

## Find records that break a rule

A geodatabase holds rules for its data: the codes of a field, its allowed range and the choices of each subtype. **Check these** names a field whose records break its codes or its range on every run. It can miss records that break only the rule of their own subtype, so tick the box below to check those. To find the records themselves, open **Options** and tick **List records that break a rule**. The tool then reads each layer once more, so a run takes longer. Tick the box again for each run.

| Rule in the list | What it means |
| --- | --- |
| Code not in the domain | The stored code has no entry in the coded domain |
| Value outside the allowed range | The number or date is below or above the range domain |
| Value does not fit the subtype | The subtype does not exist, or its own domain does not allow the value. A record without a subtype is not compared |
| Value not found in Zones | The tool suggested that the field refers to Zones, and no record there has this value |
| Date before start_date | The end date is earlier than the start date. An end date without a time covers its whole day, and an end on a day such as 1900-01-01 or 1970-01-01 counts as not filled in. A service that stores dates in UTC can move a day without a time to the day before. The names pair the two fields, such as `valid_from` and `valid_to` |
| Same shape and values as another record | A feature may be in the layer twice. Other numbers and codes of the record, with a different value in each one, do not count either. Heights and measures count, but a true curve looks like the straight line between its ends. Object IDs, global IDs, GUIDs, pictures, the key and the last editor do not count |
| Position 0, 0 far from the others | A point may have no real position. The tool cannot tell in a layer of the world in metres, in one of fewer than 100 points around that place, or in a multipoint layer |
| Value of the key is repeated | The field should identify one record of this layer, and several share a value |

Links, keys, repeated features and positions are suggestions, so check them first. The links and keys are found from names and values.

The list is `metadata/Park.checks.csv`, with the layer, object ID, field and rule. It never holds the value. To select the records in ArcGIS Pro, add the file to the map, filter it to one layer with a definition query and join it to that layer by object ID. The file covers all layers, and two layers can use the same number. Remove the join and the file from the map before the next run, because the tool describes every table in the map and gives a joined layer no list. Object IDs can change when data is exported or copied, so use the list with the same source.

- Empty values and placeholders such as `-999` break no rule.
- ArcGIS Pro gives the limits of a date range in the form of your region, such as `1/2/2020`. The range is checked when these limits or another date range of the geodatabase show which number is the day. Years of another calendar, such as 1441 or 2563, are not compared.
- Fields flagged as personal are not checked. The run says how many rules that leaves out. Only the search for repeated features compares them, by a code that is not kept or written.
- Tables without shapes are not searched for repeated records, and neither are layers with more than 2,000,000 features.
- A link is not checked when the other table has a definition query, a join or its own SQL query, because the missing record can be hidden there.
- Joined layers and query layers give counts and no list. The same goes for a layer whose object ID is the number of a person, such as `national_id`, by its name, alias, definition or values. In a joined layer the tool does not know the subtypes of the second table. Up to 10,000 records are listed for each rule, and all are counted. A key with more than 1,000,000 different values is not checked for repeats.
- The profile lists every rule under `rule_checks`. A rule that was not checked has no count, only the reason.

The tool corrects nothing. A `.checks.csv` file that it did not write stops the run.

## Write DCAT-AP and Croissant files

Open **Standard files** and tick **Also write DCAT-AP and Croissant files**. The box is off by default. The files describe your data for others. They do not upload anything.

- `metadata/Park.dcat-ap.jsonld` follows DCAT-AP 3, which European data portals read. It is written on every ticked run.
- `metadata/Park.croissant.jsonld` follows Croissant 1.1, which machine learning tools read. It lists the fields, codes, keys and links. It needs a dataset page, a publication date and at least one download with both an address and a file.

1. Export each layer that people can download, for example to CSV. The tool does not export data. Remove personal columns first, because the export holds the real values. The Croissant file does not tell a reader to load them.
2. In **Download files**, enter the address that the file will have, and choose the file on this computer. The tool reads the file to compute its checksum and never opens the address. An address that holds a private value or an access key is refused, also behind % signs. The folder is not saved.
3. Upload exactly that file. After any change to it, run the tool again.

Croissant needs a CSV, TSV or Parquet file whose columns have the same names as the fields that are not personal. The tool does not check the columns. Write dates as `2026-02-07` in CSV and TSV files, because a reader can take `1/2/2026` for the wrong day. GeoPackage, GeoJSON, ZIP and other files are listed in the DCAT-AP file only.

Choose the file again on every run. If something is missing, the run names it and removes the Croissant file of the earlier run, so that it cannot describe old data. If you untick the box, the older files stay as they are and the run says so.

Both files state the AI use and a ban on copying. The DCAT-AP file has a place for these and for the licence only beside a download address. The Croissant file names the personal fields, without their values. It gives a link in words only when tables refer to each other in a circle, when the field has a code list, when a 64-bit number field is linked, or when a text field in a CSV or TSV file is linked, because the official reader takes text such as `01` for a number and stops. The run says how many. Parquet keeps text links. The code list of such a text field, or of a date field, a 64-bit number field or an empty field in any file, stays, and the field description names it. A file with one of these two names that this tool did not write stops the run. Changes made by hand in its own files are lost in the next run. `mlcroissant` 1.1.1 can return too few rows when one `Dataset` object reads several linked tables, so open the file again for each table.

## Transfer a format 1 pair

Enable stable numeric layer and table IDs before preparing files for another application. Keep names and IDs unchanged. Under the selected output folder, transfer `metadata/Park.json` and `metadata/Park.profile.json` as a pair. The profile's `answers` property holds the SHA-256 of the exact answer bytes. Reformatting JSON or converting line endings changes this value. Regenerate the pair after edits to the map, data or answers, and have the receiving application validate the files before use.
