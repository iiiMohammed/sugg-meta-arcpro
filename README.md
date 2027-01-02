# Suggest Metadata for ArcGIS Pro

**Suggest Metadata** writes the first draft of a map description and a field dictionary from the data already in an ArcGIS Pro project. It uses rules, runs on your computer and sends nothing out. A second, optional tool can ask an AI service of your choice for field meanings. You check the draft and add the purpose, owner and terms of use. Source records stay as they are, and there is no publishing step.

## What it finds by itself

The pictures show ArcGIS Pro with metadata that the tool wrote for an invented city: five layers and tables with 37 fields. The fields had no aliases, and nobody typed a meaning or a unit. The names were clear enough for the tool to write a meaning for all 37. Three of them, such as "Owner email", say no more than the name, so the run asks the author to review them. We planted four mistakes in the data, and it found them.

The tool shows values only for fields that it knows to be harmless, such as a building type or an area. For the others it writes "Values not shown", and you can tick a field to show them.

![Metadata of the Buildings layer: a box about the map, a table with a meaning and values for each field, a box of things to check and a box of changes since the last run](docs/images/showcase-buildings.png)

*The Buildings layer. The full geometry check is an option and was off.*

| In the data | What the tool writes |
| --- | --- |
| `num_floors`, `last_insp_date` | "Number of floors", "Date of the last inspection" |
| `bldg_height_m` | "Building height" in m. The heights are not shown, because the layer holds a hidden name of a person |
| 38 heights of `-999` | "-999 means no value (38 records)" |
| Code `2` in `bldg_type` | `2 = Commercial (118)`: the stored code, its label and the count |
| `bldg_id` | "Key: different for every record" |
| `district_id` holds text, `id` in Districts holds numbers | "Refers to id in Districts", although the name and type differ |
| Three buildings that name the wrong district | "3 of 652 points are outside their area in Districts" |
| `owner_name`, `owner_email` | "Personal data: values not shown", and a warning because the map is classified as Public |
| Twelve buildings added after the first run | "652 points, 12 more than before" |

### It checks sizes against the map

![Metadata of the Districts layer with a warning that one stored area differs from the area drawn on the map](docs/images/showcase-districts.png)

*The Districts layer. One area was typed with two digits exchanged. The tool compares each stored area with the shape on the map.*

### It reads field names in other languages

![Fields of the Street trees layer with French names explained in English](docs/images/showcase-trees.png)

*The Street trees layer. The names are French, the meanings are English and the source values stay as they are. It also reads common Spanish, Portuguese, Italian, Dutch and German names.*

### It recognizes published standards

![Fields of the Bus stops layer with definitions from the GTFS reference](docs/images/showcase-stops.png)

*The Bus stops layer. The field names match GTFS, the public transport format, so the tool explains them from the GTFS reference. It also knows others, such as Darwin Core and US Census TIGER/Line.*

### It connects tables and hides people

![Fields of the Permits table with status codes, hidden applicant fields and a link to Buildings](docs/images/showcase-permits.png)

*The Permits table. `bldg_id` leads to the Buildings layer. The applicant's name and mobile number are not shown.*

### It finds records that break your own rules

A geodatabase can say which codes, ranges and subtypes are allowed. The tool warns when a field breaks them. Tick **List records that break a rule** to get a CSV file with the object ID of each such record, also for links to a missing record and for repeated keys. It never shows the values. See the [author guide](docs/author-guide.md).

### It can ask an AI model, if you want

**Suggest Meanings with AI** is a separate, experimental tool for fields that the rules cannot explain. You choose the service, also one on your own computer. The first run sends nothing and shows the exact text. After your tick it sends names, aliases and types, never values. You then tick the suggestions to use. In a blind test about 1 in 25 suggestions was wrong, so read each one. See the [author guide](docs/author-guide.md).

### It opens with what a reader needs first

![Start of the map metadata with the purpose, the layers, the revision date and a box about security and privacy](docs/images/showcase-map.png)

*The start of the map description. The author ticked **Prohibit scraping and copying**, so it carries a warning. The warning does not block anyone.*

Every result is a suggestion. Read [Known limits](#known-limits) before you rely on it.

## First run

Use a licensed Windows installation of ArcGIS Pro. It is tested on Pro 3.8 with Python 3.13. Other versions are not tested. Pro supplies all runtime dependencies. The tool runs locally and uses the connections already present in the map. Choose local sources if you need to work disconnected.

1. Back up the project and any existing metadata files. Work on a copy.
2. For a ZIP, compare the SHA-256 returned by `Get-FileHash .\toolbox.zip -Algorithm SHA256` with the supplied digest. Stop on a mismatch. Files ending in `-review.zip` are internal test builds.
3. Extract everything to an empty folder. Keep the directory structure intact. You can also use a clean source checkout.
4. In **Catalog**, right-click **Toolboxes**, choose **Add Toolbox** and select [src/suggest_metadata.pyt](src/suggest_metadata.pyt). ArcGIS Pro can ask whether you trust the toolbox code. Allow it only for a copy from a source you trust.
5. Open **Suggest Metadata**. Choose the map and an existing writable folder. The initial output folder is the project home.

   ![Catalog pane with the Suggest Metadata tool under suggest_metadata.pyt](docs/images/catalog-toolbox.png)

6. Complete the required entries, choose one set of data terms and inspect **Fields**. Select **Run**. Read warnings, confirm your selections and inspect map and item metadata before saving the project.

### The form

<img src="docs/images/tool-form.png" alt="Suggest Metadata form with the title, purpose, owner and licence of the invented city" width="420">

*Only you can answer these questions about the map. In this example they came from a prepared `metadata/defaults.json`.*

<img src="docs/images/tool-fields.png" alt="Fields section of the form with suggested English meanings for French field names" width="420">

*The field meanings are already filled in. Correct them where needed. A name that the tool does not recognize stays empty for you.*

The pictures were taken in ArcGIS Pro 3.8 after the second run. To build a project with the same data, run `propy.bat tests/showcase.py C:\CityDemo` from a source checkout in a licensed ArcGIS Pro Python prompt. Run the tool, close the project, add the twelve buildings with `propy.bat tests/showcase.py --grow C:\CityDemo` and run the tool again.

### Output files

For a map named **Park**, the tool writes `metadata/Park.json` for reusable answers and `metadata/Park.profile.json` for observed properties, field summaries and an answers digest. With **List records that break a rule** ticked it also writes `metadata/Park.checks.csv`. To list the map in a data portal or a machine learning catalogue, tick **Also write DCAT-AP and Croissant files** under **Standard files**. See **Write DCAT-AP and Croissant files** in the [author guide](docs/author-guide.md). Use separate folders for unrelated maps. On a rerun, saved answers take priority over defaults.

**Before editing or sharing** retain the selection criteria, especially for standalone tables in Pro 3.8. Recheck the selected rows after a run and when reopening a project. Inspect both JSON files and the project for confidential information. Automatic screening can miss sensitive content.

See the [author guide](docs/author-guide.md) for an example, privacy precautions, selection behavior and recovery steps.

## Known limits

- **Personal data can remain visible.** The tool screens names, aliases and values with rules, and these rules miss many fields about people. The protection is that values are hidden unless the field is known to be harmless. So look at the values yourself before you tick a field in the form to show them. A person's name can still stay in a field that you tick, or in one that is named as a category or a place. Read every output before sharing it.
- **Review every meaning.** In a test of this version on 47 public layers that it had not seen before, about 1 in 14 of the meanings shown was wrong, and about 1 in 5 fields had none. For English field names with an Arabic alias, about 1 in 9 was wrong, mostly Arabic words with two readings. Fields in other languages, such as German and Spanish, mostly stay empty.
- **The key of a table is often not named.** In the same test the tool found 11 of 25 keys. An empty key does not mean that the table has none.
- **Imagery is not supported.** Only feature layers and standalone tables are described. Raster and other layers are left out. The form and the run name them in a warning, but the description does not mention them.
- **Arabic field names have limited support.** They are kept as written, and Arabic labels for a person or their numbers are screened, in names and aliases. The tool suggests an English meaning when it knows every word of the name or alias, so long survey questions and rare words stay untranslated. An Arabic alias is also shown as it is in the description. In an earlier trial on public map layers about half of the Arabic names stayed empty. A layer with an Arabic name is linked to other tables only by a shared field name.
- **Links between tables are suggestions.** Matching names and values are not proof of a relationship. Check each one.
- **Enterprise geodatabases have limits.** They were tested in SQL Server, Oracle and PostgreSQL with invented data. ArcGIS does not check the geometry of versioned layers, nor of `ST_Geometry` in Oracle, so the tool reports that check as failed. A layer added from the database is named `database.owner.table`. That name goes into the metadata, the JSON files and the list of broken rules, so rename the layer first. A short name also gives better suggestions. ArcGIS lists a few fields, such as `AREA` and `LEN`, as `database.owner.table.AREA`. The tool shows and saves that full name, and renaming the layer does not change it. ArcGIS may not give the alias of such a field, so type its meaning in the form.
- **Some sources are not tested.** These are query layers and data with measures (M).

## Version

This is version 0.2.0, an early release. The number is saved as `tool` in the profile. Version 1.0.0 is kept for when the tool works well on most data.

## Verification and licence

In a source checkout or source ZIP with pytest available, run `python -m pytest -q`. A checkout is required for Git-specific checks and packaging. In a licensed ArcGIS Pro Python prompt, run `propy.bat tests/smoke_pro.py` to verify the workflow with a disposable project, synthetic trees and a table of visits.

The software is licensed under the [Apache License, Version 2.0](LICENSE). Your data retains its own terms. ArcGIS Pro is a separate prerequisite.
