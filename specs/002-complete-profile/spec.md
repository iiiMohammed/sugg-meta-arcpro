# 002 · Complete field information in the outputs

Status: Approved, 2026-12-23. Three additions came with the approval: show subtypes and domains, keep the item metadata compatible with an Esri portal, and improve the tags. FR9 to FR15 cover them.

A person, script or AI assistant that opens `metadata/<map>.profile.json` can read what each coded value means, what each field means and which checks were skipped.

## Problem

Observed with one synthetic layer, outside ArcGIS Pro:

1. A coded field stores 1 for "Date palm". The profile and the field table keep "Date palm" and its count and drop the 1. A reader cannot write a correct filter for the stored data.
2. A meaning typed by the author is saved in the answers file only. The profile keeps the tool's suggestion, or nothing. A reader of the profile alone misses the author's definition.
3. The run warns "Review the saved profile for details" when a check or statistic is skipped. The profile leaves the notes out. An existing test keeps arbitrary note text out of the profile, so the warning and the file disagree.

## Requirements

- FR1. Keep the existing `values` pairs of label and count unchanged. Add `codes` to each field that has coded values from a domain or subtype. Each entry has `code`, `label` and `count`.
- FR2. List declared codes even when no row uses them, with a count of 0. List a stored value that has no declared label with a null `label`. Use a null `count` when the scan stopped counting distinct values.
- FR3. Save up to 250 codes per field. For a longer list, omit `codes` and add a note. Never save a partial list without saying so.
- FR4. Omit `codes` for a personal field. Screen codes as well as labels, including codes that no row uses. A sensitive code marks the whole field as personal.
- FR5. In the field table, show the code beside its label, for example `1 = Date palm (30)`. Keep the existing size limit.
- FR6. Add `meaning` to every field, with `text`, `unit` and `basis`. Use the same order of priority as the field table: author, then suggestion, then alias. Leave `text` and `basis` empty when nothing is known. Keep `suggested` unchanged.
- FR7. Add `notes` to each layer. Save only messages defined by the tool. Never save provider errors, paths, queries or source values.
- FR8. Keep `format` at 1 and raise the tool version. Do not change, rename or remove an existing key.
- FR9. Add `domain` to a field with a domain: its `name`, its `kind` and, for a range domain, the allowed `range`. When the domain is not the same in every subtype, save `{"varies_by_subtype": true}` instead.
- FR10. Add `subtypes` to a layer that has them: the controlling `field`, and each subtype's `code`, `name` and the `fields` whose domain is specific to it. Leave out personal fields. Withhold a domain whose name or limits are sensitive.
- FR11. Show the same information to people. The field table names each domain. A subtype table follows it.
- FR12. Write only HTML that an Esri portal supports. Show links as links. Write the terms of use as escaped HTML paragraphs, because a portal ignores plain line breaks. Keep the summary under 2,048 characters and the description under 64 KB.
- FR13. Reject a title with a character that Esri does not allow in an item title. Warn when a layer or table name has one, and never rename it.
- FR14. Build tags in this order: the author's keywords, area, topic in search words, layer and table names, subtype names, places. Split at commas, remove repeats and stop at 20. A layer gets tags from its own content and its geometry type.
- FR15. Spell out a less-than sign in the summary and credits, because a portal removes the rest of the text after it. Keep the sign, escaped, in the description and terms.
- FR16. Keep the description readable after publishing a service, which removes `h3`, breaks a link whose URL needs escaping, and shows service and layer text without markup. Write headings as bold paragraphs, show such a URL as text, and put white space between blocks and cells.

## Example

```json
{
  "name": "species_cd",
  "values": [["Acacia", 30], ["Date palm", 30]],
  "codes": [
    {"code": 1, "label": "Date palm", "count": 30},
    {"code": 2, "label": "Acacia", "count": 30},
    {"code": 3, "label": "Olive", "count": 0}
  ],
  "meaning": {"text": "Tree species", "unit": "", "basis": "author"}
}
```

## Compatibility with a format 1 consumer

Before implementation, the design was checked on 2026-12-23 against an exporter that reads format 1. The three additions were inserted into two stored test profiles.

- The profile check and the code check reported no problems. All 8 exported ISO and GeoCroissant files were byte for byte the same as before.
- Adding the code inside `values` made the exporter fail, because it expects two items per entry. This is why FR1 uses a separate key.
- After implementation, the exporter accepted 47 profiles built by the changed engine from the open data benchmark. All 164 exported files were identical to those from the previous engine. A profile with subtypes also gave identical files.

The exporter ignores the new keys. Exporting codes to ISO or GeoCroissant needs a separate change there.

## Compatibility with an Esri portal

- Checked against Esri documentation on 2026-12-23: [supported HTML](https://doc.esri.com/en/arcgis-enterprise/latest/administer/supported-html.html), [item limits](https://developers.arcgis.com/rest/users-groups-and-items/common-parameters/) and [item details](https://doc.esri.com/en/arcgis-enterprise/latest/share/configure-item-details.html).
- Checked with software: Esri's published [HTML sanitizer](https://github.com/Esri/arcgis-html-sanitizer) 4.2.0 returned the generated map description, layer description and terms of use unchanged.
- Checked on a test portal on 2026-12-23: one private map item with synthetic text, deleted afterwards. The title, tags and credits were stored unchanged, and a search by area and subtype tags found the item. The description and terms kept all text. The portal only rewrote the link attributes. The summary lost everything after a less-than sign, which led to FR15.
- Checked by publishing on 2026-12-23: one private synthetic map from ArcGIS Pro 3.8, published as a map image service to a test portal, deleted afterwards. The corrected summary, 10 tags in order, credits, domains, subtypes and the full metadata of the layer and table were correct. The item title was the service name, not the map title. Headings, an escaped link and the plain service text were damaged, which led to FR16.
- Checked by publishing once more on 2026-12-23 with the same method: headings stayed bold, the escaped URL was complete as text, the licence link kept its address, and service, layer and table text no longer ran together. The rest was still correct and the smoke test passed. Two limits remain. The item title is the service name. Plain service text shows `&amp;` and `&lt;` for `&` and `<`, and empty table cells appear only as spaces.
- Not checked: how the item page looks, the Share Web Layer pane in ArcGIS Pro, hosted feature layers, long descriptions in a service and other portal versions. Esri documents that sharing a selection of layers stores only the summary and tags from the Sharing pane. Share the whole map to carry the full metadata.

## Edge cases

- Two subtypes can give one code different labels. Keep the current joined label, such as `Open / Active`.
- Two codes can share one label. `codes` lists both. `values` keeps the combined count.
- An unlabelled text value longer than 100 characters is not listed as a code.
- In a joined layer, field names carry a table prefix, so subtypes may not be recognized.
- Codes can be text or numbers. Keep the stored type and spelling.

## Acceptance

- A synthetic coded field round-trips every code, label and count, including an unused code and an undeclared value.
- A personal field, and a field with a sensitive unused code, contain no `codes`.
- An author's meaning appears in the profile and matches the field table. The answers digest stays correct.
- A skipped check appears in `notes`. The existing test for arbitrary note text still passes for unknown messages.
- Existing profile keys and values stay the same for the same input, except `tool`.
- The open data benchmark raises "Stored codes are kept beside their labels" from 0 of 77 to 77 of 77 with no check below its baseline, once its `kept_codes` adapter reads `codes`.
- A format 1 exporter accepts a pair written by the changed toolbox. The ArcGIS Pro smoke test passes on a licensed machine.

## Out of scope

Unique keys and links between tables, missing-value markers, collection method and accuracy, ArcGIS field description metadata, and a single file that also holds the owner, licence and AI use. Each needs its own specification. Standards export and publishing stay out of this toolbox.
