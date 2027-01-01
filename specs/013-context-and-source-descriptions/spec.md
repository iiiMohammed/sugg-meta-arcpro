# 013: Field meanings from the source's own descriptions, the table and the values

Status: Approved, 2026-12-26

The toolbox should be stronger than qsv, which writes field meanings with a language model. The toolbox stays plain Python, offline and without a model.

## What "stronger" can mean without a model

A model writes something for every field, also when it does not know. Rules cannot do that, and `PRODUCT.md` puts an honest gap before a confident guess. So the goal is:

- more fields explained than today,
- fewer wrong meanings than qsv,
- no personal value in the output,
- the data owner's own description used wherever one exists.

The goal is not to fill every field. Codes such as `hist_3` or `t1key` stay empty unless the source explains them.

## Requirements

### The source's own descriptions

- FR1. Read the field definitions in the metadata of the source dataset. Use one as the meaning when it says more than the name. It comes after the author's saved answers and the shared defaults, and before the alias.
- FR2. Give these meanings their own basis, "source metadata". Skip text that repeats the name, the standard text that ArcGIS writes for its own fields, and text that is not in English.
- FR3. Screen a definition for personal data before it is shown. A definition that points to a person hides the values of that field.
- FR4. A source without metadata, or with metadata that cannot be read, gives no error and no meaning.

### The table around the field

- FR5. When the names of several columns are dates, months, years or ages, say what each column holds: "Value on 12 October 2020" or "Number of people aged 67". Do this only when at least three columns have the same form. Leave dates empty when the order of day and month is unclear.
- FR6. Name what a general field describes when the table title settles it: `status` in "Traffic signals" is "Status of the traffic signal". A title that names a census, a survey or statistics settles nothing.
- FR7. Read a short form from the title or a neighbouring name only when exactly one reading fits.

### The name

- FR8. Read names of more than seven words, and names that start with a year, when every part is known.
- FR9. Recognize the field names of the UK Office for National Statistics and the US Census TIGER files with their year, such as `lad23nm`.
- FR10. Accept ordinary English words from a bundled word list when the whole name is made of them. Leave a name empty when a shapefile cut it after ten letters and the last part is unclear.

### The values

- FR11. Say that a field is a yes or no field when all its values are, and that it is a web link when nearly all of them are.
- FR12. Never write a value in a meaning. A personal field gets nothing from its values.

## Unchanged

Format 1, saved answers and source rows. A field that is hidden today stays hidden.

## Licence and size

The word list is SCOWL, which may be copied and sold when its notice is included. The part that the trial uses takes about 0.2 MB compressed. The notice goes into the package and `docs/provenance.md`.

## Evidence from a trial

The trial was built outside the repository on top of the code for specification 014. FR1 to FR4 were not part of it. The rules were written on 612 open tables. Then a first unseen set was read and used for corrections, and a second one was read once with the rules frozen.

| 257 described fields in 17 unseen tables, names only | Specification 014 | Trial |
|---|---|---|
| Right, a plain name shown as text included | 169 | 193 |
| Wrong or misleading | 7 | 10 |
| Left empty | 81 | 54 |

- With the field aliases as well, both versions leave 18 of the 257 fields empty. Specification 014 then has 237 right and 2 wrong. The aliases already do most of the work where a publisher wrote them.
- On ArcGIS layers with their aliases, the gain is small. Of about 105,000 fields in 5,072 layers, 25.5% are empty with specification 014 and 22.9% with the trial.
- A first version of FR10 was wrong for about one new meaning in six on ArcGIS layers, because shapefile names are cut. The rule about ten letters came from that. In a new sample about 140 of 150 were acceptable, mostly plain names shown as text.
- Field definitions are rare in public ArcGIS items. Of 900 feature services from 669 owners, 828 have metadata and 11 hold a definition written by the owner. These describe the online item. The geodatabase behind it was not checked, and official datasets such as FEMA flood maps do define their fields.
- One person wrote the rules and judged the results.

### qsv on the same 17 tables

qsv 30 ran once on 2026-12-26 with a local Gemma 4 E4B model and settings that repeat the same answer. The same person judged both tools by the same rule. The numbers for specification 014 come from its final code.

| 257 described fields | Specification 014, names only | Specification 014, names and aliases | Trial, names only | qsv with the model |
|---|---|---|---|---|
| Right, a plain name shown as text included | 172 | 237 | 193 | 249 |
| Wrong or misleading | 4 | 2 | 10 | 8 |
| Left empty | 81 | 18 | 54 | 0 |

- qsv is still ahead on coverage. It read the names, the values and the other columns, but not the aliases, because a CSV file has none.
- With aliases the toolbox has fewer wrong meanings, 2 against 8, and it leaves a gap where it does not know.
- The code for 014 changed after these tables were read: three heating and insulation ratings moved from wrong to right. On names alone it had 169 right and 7 wrong when it was blind.
- Seven more qsv answers are vague or doubtful, such as "Location Code" for the code of a local authority. They count as right here.
- qsv gave no sign of a wrong guess. It explained `photo_supply`, the share of a roof with solar panels, as photographs of the property, and `bng_e`, a British grid coordinate, as an environmental measurement.
- qsv copied example values of property addresses and of business contacts into its output.
- Of the 18 fields that the toolbox leaves empty, 6 are air quality codes such as `pm25` and two are the plurals `eastings` and `northings`. Fixed lists can close these.

### The finished rules

The rules were finished on 2026-12-26 and then measured on 14 more tables that nobody had read: 211 fields, 176 of them described. They come from publishers that also appear in the earlier sets, but no table shares half of its columns with an earlier one. The same person judged them by the same rule. qsv did not run on these tables.

| 176 described fields in 14 new tables | Names only | Names and aliases |
|---|---|---|
| Right, a plain name shown as text included | 123 | 174 |
| Wrong or misleading | 4 | 1 |
| Left empty | 49 | 1 |

- One survey with whole questions as names holds 21 of the 49 empty names. The rules for sentences came after this measurement, so they are not in the table.
- On the 257 fields above, 54 stay empty on names alone and 7 with the aliases. Those tables were known by then, so this is not a blind result.
- On 612 open tables, 14% of 7,133 fields are empty on names alone, against 32% before. With the aliases it is 7% against 12%.
- On 24,574 fields of ArcGIS layers with their aliases, 25.0% are empty against 25.8%. Most of these names are codes that only the source can explain.
- After this measurement an independent review found faults in rare names, such as years before 2000 and buildings by age. They are fixed, and the numbers for these sets did not change.
- No field in these sets that was hidden before is shown.

## Acceptance

- On unseen tables, no more than 5% of the meanings are wrong.
- On the same unseen tables with the same input, the toolbox has fewer wrong meanings than qsv, and shows no personal value.
- The share of empty fields falls on ArcGIS layers with their aliases, against specification 014.
- No field that was hidden before is shown.
- The suite, the open data benchmark and the speed limit pass, and so does the smoke test in ArcGIS Pro with a source that has field definitions.

## Out of scope

A language model, any network access, and changes to the metadata of the source.
