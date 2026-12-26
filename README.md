# Suggest Metadata for ArcGIS Pro

**Suggest Metadata** writes the first draft of a map description and a field dictionary from the data already in an ArcGIS Pro project. It uses rules, runs on your computer and sends nothing out. You check the draft and add the purpose, owner and terms of use. Source records stay as they are, and there is no publishing step.

## What it finds by itself

The pictures show ArcGIS Pro with metadata that the tool wrote for an invented city: five layers and tables with 37 fields. The fields had no aliases, and nobody typed a meaning or a unit. The names were clear enough for the tool to write a meaning for all 37. Three of them, such as "Owner email", say no more than the name, so the run asks the author to review them. We planted four mistakes in the data, and it found them.

![Metadata of the Buildings layer: a box about the map, a table with a meaning and values for each field, a box of things to check and a box of changes since the last run](docs/images/showcase-buildings.png)

*The Buildings layer. The full geometry check is an option and was off.*

| In the data | What the tool writes |
| --- | --- |
| `num_floors`, `last_insp_date` | "Number of floors", "Date of the last inspection" |
| `bldg_height_m` | "Building height", 3.2 to 39.7 m |
| 38 heights of `-999` | "-999 means no value (38 records)". They stay out of the range. |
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

### It opens with what a reader needs first

![Start of the map metadata with the purpose, the layers, the period covered and a box about security and privacy](docs/images/showcase-map.png)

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

For a map named **Park**, the tool writes `metadata/Park.json` for reusable answers and `metadata/Park.profile.json` for observed properties, field summaries and an answers digest. Use separate folders for unrelated maps. On a rerun, saved answers take priority over defaults.

**Before editing or sharing** retain the selection criteria, especially for standalone tables in Pro 3.8. Recheck the selected rows after a run and when reopening a project. Inspect both JSON files and the project for confidential information. Automatic screening can miss sensitive content.

See the [author guide](docs/author-guide.md) for an example, privacy precautions, selection behavior and recovery steps.

## Known limits

- **Personal data can remain visible.** The tool screens names, aliases and values with rules. A person's name in free text, such as a notes field, or under an unrelated field name can stay in the project metadata and both JSON files. So can a plain `name` field beside only a phone number or email address. So can rare short forms of an owner field, such as `GRANTOR1_NAME`. Read every output before sharing it.
- **Many fields still need you.** The tool leaves a meaning empty when it does not recognize the whole field name. In a trial on 1,213 public tables, about half of the fields stayed empty.
- **Imagery is not supported.** Only feature layers and standalone tables are described. Raster and other layers are left out. The form and the run name them in a warning, but the description does not mention them.
- **Arabic field names have limited support.** They are kept as written, and common Arabic labels for personal data are screened. The tool does not suggest a meaning from an Arabic name. Enter the meaning in English. A layer with an Arabic name is linked to other tables only by a shared field name. Arabic names were checked offline with invented data and not yet in ArcGIS Pro.
- **Links between tables are suggestions.** Matching names and values are not proof of a relationship. Check each one.
- **Some sources are not tested.** These are enterprise geodatabases, query layers and data with measures (M).

## Version

This is version 0.1.0, an early release. The number is saved as `tool` in the profile. Version 1.0.0 is kept for when the tool works well on most data.

## Verification and licence

In a source checkout or source ZIP with pytest available, run `python -m pytest -q`. A checkout is required for Git-specific checks and packaging. In a licensed ArcGIS Pro Python prompt, run `propy.bat tests/smoke_pro.py` to verify the workflow with a disposable project, synthetic trees and a table of visits.

The software is licensed under the [Apache License, Version 2.0](LICENSE). Your data retains its own terms. ArcGIS Pro is a separate prerequisite.
