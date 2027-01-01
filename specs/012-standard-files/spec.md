# 012 · Files in DCAT-AP 3 and Croissant 1.1

Status: Approved, 2026-12-26, including the change to spec 001.

A map author can tick one box and get, beside the two JSON files, a DCAT-AP 3 record for data portals and a Croissant 1.1 record for machine learning tools. Both pass the public validators.

## Problem

The saved pair already holds most of what the two standards ask for, but in our own format. No portal or machine learning tool reads it. [Spec 001](../001-standalone-toolbox/spec.md) leaves standards export to the release workflow, so a person who uses only this toolbox has no standard file at all.

This spec changes that one sentence of spec 001 for these two files. ISO and GeoCroissant files, publishing and release validation stay out of this toolbox.

## What was checked

On 2026-12-26 a throwaway script turned an invented profile (60 trees, 120 visits, one personal field, one link) into both formats. It used the current engine on main.

| Trial | Result |
|---|---|
| DCAT-AP without a download entry | Passes the official 3.0.1 SHACL shapes |
| DCAT-AP with a download entry but no address | Fails: `dcat:accessURL` is mandatory |
| DCAT-AP with an address | Passes |
| Croissant without download files | Fails: every field needs a source |
| Croissant with files but no checksum | Fails: `sha256` or `md5` is needed, unless the data is marked as live |
| Croissant with files, addresses and checksums | Passes `mlcroissant` 1.1.1, which then read all 60 and 120 rows and the 3 codes |

Four traps were found:

- `mlcroissant` accepts a record without `url` and `creator`, and only warns about `license` and `datePublished`. The specification requires all four. The toolbox must check them itself.
- The context printed in the Croissant specification uses `http://schema.org/`. The official validator rejects it and accepts `https://schema.org/`.
- The specification writes a link between fields as `"references": {"@id": …}`. The official reader stops on it, and reads the form in the official example records, `{"field": {"@id": …}}`.
- `mlcroissant` 1.1.1 can return too few rows, or stop, when one `Dataset` object reads several tables that refer to each other. Opening the record again for each table reads every row. The links are correct, so they stay, and the author guide must say this.

## What we have and what is missing

| Needed | DCAT-AP 3 | Croissant 1.1 | Today |
|---|---|---|---|
| Title, description | Mandatory | Required | Have |
| Publisher or creator | Mandatory for the catalogue | Required | Have, from Owner |
| Licence | Recommended, on the download | Required | Have for the listed licences. Custom terms have no address |
| Keywords, contact, dates covered, extent | Recommended or optional | Keywords recommended | Have |
| Update frequency, access rights | EU code lists | Not used | Have. All eight frequencies have an exact EU code |
| Theme | EU code list | Not used | Partly. See FR5 |
| Fields, types, keys, links, code lists | No place for them | Record sets | Have |
| Page of the dataset | Optional | Required | **Missing** |
| Publication date | Optional | Required | **Missing** |
| Version | Optional | Recommended | **Missing** |
| Address of each download | Mandatory when a download is listed | Required | **Missing** |
| Checksum of each download | Optional | Needed by the validator | **Missing** |

## Requirements

- FR1. Add one checkbox, **Also write DCAT-AP and Croissant files**, off by default. When it is off, the form, both JSON files and the project metadata stay as they are.
- FR2. Write `metadata/<map>.dcat-ap.jsonld` and `metadata/<map>.croissant.jsonld`. The ending keeps them apart from the `*.json` answers that the tool reads from the same folder. Replace them together with the existing pair, and restore all of them when a run fails.
- FR3. Add optional entries under **Standard files**: dataset page, publication date, version, and a table with one row per layer for the download address and the finished file on this computer. Save them in the answers, except the local path. Apply the existing checks for credentials and signed links.
- FR4. Compute SHA-256 and size from the chosen local file. Never open the address: the toolbox stays offline. Say that the checksum belongs to the local file, and that the author must upload that same file.
- FR5. Describe the map as one dataset in a catalogue of one entry. Take the frequency and access right from the EU code lists: Public is `PUBLIC`, Restricted is `RESTRICTED`, Confidential is `CONFIDENTIAL` and Secret is `NON_PUBLIC`. Add a theme only where the topic category has a clear match, and otherwise leave it out and say so. No official mapping from ISO topics to EU themes was found.
- FR6. In Croissant, write one record set for each layer with a download, and one enumeration for each code list. Carry over meanings, units, types, the key and the links between tables. Leave out a link whose other table has no download. Give a link in words only when its field already refers to a code list, when it would close a circle, when it joins 64-bit numbers, or when it joins text in a CSV or TSV file, because the official reader cannot read these correctly. Say how many. The code list of a text field in such a file, or of a date field, a 64-bit number field or an empty field in any file, is named in words too.
- FR7. Write the DCAT-AP file on every ticked run. Write the Croissant file only when every required property is known and the files are CSV, TSV or Parquet, the formats in which the official reader finds a column by name. Otherwise list what is missing by the name of its form entry, and never fill a gap with an invented value.
- FR8. When a Croissant file can no longer be written, take away the one from the earlier run, so that it cannot describe old data. Undo this when the run fails. Never replace or remove a file that the toolbox did not write: stop and say so.
- FR9. A personal field appears in Croissant by name, type and meaning only, and without a source, so that a download without that column can be read. No sample rows or statistics go into either file.
- FR10. State the author's AI use answer in the Croissant file as usage information, so that a machine learning tool does not receive the data without it. State it, with a ban on copying, beside each download in the DCAT-AP file too.
- FR11. Use only the Python that ships with ArcGIS Pro. The validators are for development tests and are not packaged.

## Topic categories and EU themes

| EU theme | Topic categories |
|---|---|
| AGRI | farming |
| ECON | economy |
| ENVI | biota, climatologyMeteorologyAtmosphere, environment, inlandWaters, oceans |
| HEAL | health |
| REGI | boundaries, location, planningCadastre |
| SOCI | society |
| TECH | extraTerrestrial |
| TRAN | transportation |
| None | elevation, geoscientificInformation, imageryBaseMapsEarthCover, intelligenceMilitary, structure, utilitiesCommunication, disaster |

## Comparison with qsv

[qsv](https://github.com/dathere/qsv) (MIT) writes both formats from a CSV file, with one mapping file per standard. Worth borrowing: the mapping as data that is separate from the code, and validation with `pyshacl` and `mlcroissant`. No code is copied.

qsv reads one table at a time. A map gives us several layers with links, coded values, subtypes, coordinate systems and author-checked meanings, and we hide personal fields.

## Acceptance

- An invented map with a layer, a table, codes, a link and a personal field gives a DCAT-AP file with no violation of the 3.0.1 shapes, with and without downloads.
- Its Croissant file passes `mlcroissant` 1.1 with no error, and the library reads the same number of rows as the profile states.
- Removing each required entry in turn stops the Croissant file and names the entry.
- No value of the personal field, local path or credential appears in either file.
- With the box off, all outputs are byte for byte the same as before, apart from the tool version.
- A format 1 exporter accepts the pair with the new answer keys, and ignores the two new files in the folder.
- The smoke test passes in ArcGIS Pro 3.8.

## Out of scope

GeoCroissant, GeoDCAT-AP, DCAT-US, the EU rules for high-value datasets, statistics in Croissant, exporting the data itself, uploading, and registering in a portal. DCAT-AP has no place for a field dictionary, so that stays in the metadata, the profile and Croissant.

## Sources

- [DCAT-AP 3.0.1](https://semiceu.github.io/DCAT-AP/releases/3.0.1/) and its [SHACL shapes](https://github.com/SEMICeu/DCAT-AP/tree/master/releases/3.0.1/shacl), read from the official repository.
- [Croissant 1.1](https://docs.mlcommons.org/croissant/docs/croissant-spec-1.1.html), read from the official repository.
- EU code lists for [frequency](https://op.europa.eu/en/web/eu-vocabularies/concept-scheme/-/resource?uri=http://publications.europa.eu/resource/authority/frequency) and [access right](https://op.europa.eu/en/web/eu-vocabularies/concept-scheme/-/resource?uri=http://publications.europa.eu/resource/authority/access-right).
- The [data theme](https://op.europa.eu/en/web/eu-vocabularies/concept-scheme/-/resource?uri=http://publications.europa.eu/resource/authority/data-theme) list, version 20241211-0.
