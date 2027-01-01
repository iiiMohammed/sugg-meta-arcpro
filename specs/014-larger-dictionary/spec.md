# 014 · Larger English dictionary and Arabic field names

Status: Approved, 2026-12-26

Two additions: a much larger dictionary of English field names, and one for Arabic names. Both stay inside the toolbox as plain Python, without AI and without a network.

## Problem

Specification 006 left about half of the fields without a meaning. Arabic names never get one.

| Unseen fields before this work | Left empty |
|---|---|
| Public ArcGIS layers, names in Latin letters | 51.1% |
| Public ArcGIS layers, Arabic names | 100% |

## English names

- FR1. Add about 2,800 plain words, 130 short forms and 250 whole names to `glossary.py`.
- FR2. Recognize five more published layouts from several of their field names together: NENA NG9-1-1, KML converted by ArcGIS, the US National Bridge Inventory, the US National Wetlands Inventory and the World Database on Protected Areas.
- FR3. Read a short form with several meanings only when a neighbour in the name or table settles it. `st_name` is a street, and `st` alone stays empty.
- FR4. Read `_l` and `_r` as the left and right side only when the table holds both.
- FR5. Leave the meaning empty for codes that only look like words, such as `pct120059`.

## Arabic names

- FR6. Write the English meaning of an Arabic name or alias. The new module `arabic.py` holds the words and the grammar: possession, adjectives, counts, numbers, units, years and "in Arabic" or "in English" endings. An Arabic alias on an English field name is the description of the data owner, also when it is a phrase. It wins unless the name is part of a published standard, says clearly more, shows which of two meanings an Arabic word has, or has nothing in common with an alias of one word. The description also shows such an alias as it is, below the field name. (Changed on 2026-12-26. Before that, a clear English name won.)
- FR7. Every word must be known. One unknown word leaves the meaning empty.
- FR8. Accept common spelling differences, such as with or without hamza.
- FR9. A shapefile cuts an Arabic name after five letters. Complete it only when one known word fits.
- FR10. Give these meanings their own basis, "translated from Arabic", so that the author can see where they came from.
- FR11. Store the Arabic words in Latin signs, because repository files hold English only.

## Personal data

- FR12. Screen the English reading of Arabic names for personal data too, such as words for telephone, employee and tenant.
- FR13. Moved out. Owner names in short forms such as `OWN_NAME` are hidden by a separate, earlier change, because that must not wait for the dictionary.
- FR14. A new word must never show a field that was hidden before. The trial has one exception, listed below.

## Unchanged

The order of specification 006 (FR7), format 1, saved answers and the source rows stay as they are. An empty meaning is still better than a wrong one.

## Sources and licence

- The words were chosen from field names seen in public ArcGIS web maps and in the catalogues of Socrata and Opendatasoft sites. The English meanings are our own wording. No publisher description and no row is copied into the toolbox.
- The SCOWL word list was used only to check spelling. It is not shipped.
- Collected tables stay outside Git.

## Evidence from a trial

The trial was built outside the repository. Test tables were set aside before anyone read them, and each set was read once.

| Share of fields | Empty before | Empty after | New meaning before | New meaning after |
|---|---|---|---|---|
| First unseen set, 14 Socrata sites | 40.7% | 28.1% | 21.3% | 25.8% |
| First unseen set, ArcGIS layers, Latin names | 46.8% | 34.3% | 28.0% | 35.8% |
| First unseen set, ArcGIS layers, Arabic names | 100% | 52.7% | 0% | 47.3% |
| Second unseen set, ArcGIS layers, Latin names | 51.1% | 39.9% | 25.3% | 32.6% |
| Second unseen set, ArcGIS layers, Arabic names | 100% | 56.1% | 0% | 43.9% |

The remaining share is plain English names, shown as text. The second set has 8,887 layers with 189,471 fields, from owners not used before.

The author of the rules read random new or changed meanings beside the publisher's label:

| Sample of the second set | Right | Wrong or unclear |
|---|---|---|
| 150 names in Latin letters | 144 | 6 |
| 150 Arabic names | 145 | 5 |

- In the first set about 90% of 150 Arabic meanings were right. That was an estimate and not a count. Those mistakes were corrected before the second set was collected.
- The mistakes of the second set were corrected afterwards where a safe rule exists. The result was not measured again on unseen names. `catchid` and `pop_pov_per` remain wrong.
- The 271 different Arabic names of the second set come from a small number of maps, so this figure is less certain than the English one.
- One person judged the samples, and that person also wrote the rules.
- Open data benchmark: 89.0% on average, with 18 checks better and one worse. The worse one, `area_in_meters`, comes from a separate change of the unit rules.
- On the development tables 69 more names are hidden. Two became visible, `outpatient_rate` and `total_outpatient_visits`. Both are statistics.
- Scan speed: 0.24 to 0.25 s, against a limit of 0.6 s.
- The offline tests pass after two of them were changed: the ambiguous short forms (FR3) and `own_nm`, which now belongs to the separate change of FR13.

### Two more unseen sets

A third and a fourth set were collected from owners not used before, about 7,500 layers each, and read once. Mistakes found in one set were corrected before the next was collected.

| | Third set | Fourth set |
|---|---|---|
| Latin names left empty, before and after | 51.3% and 42.1% | 48.2% and 37.4% |
| Arabic names with a new meaning | 53.7% | 57.0% |
| Right among 150 different Latin names with a new or changed meaning | 134 (89%) | 135 (90%) |
| Right among all different Arabic names with a meaning | 51 of 57 (89%) | 57 of 60 (95%) |
| Right among 150 random fields with a meaning, the method of specification 006 | not read | 146 (97%) |

- The two ways of counting differ, because common fields such as `OBJECTID` and `last_edited_date` recur. A reader of a map meets the 97%. A rare name that the old rules left empty is right about nine times in ten.
- The mistakes of the fourth set were corrected where a safe rule exists: Esri forecasts ending in `_FY`, `card`, `cord` and a lone Arabic word that means either parking or status. That last correction was not measured on unseen names.

### Comparison with qsv

Fifteen unseen tables from Vancouver, Brisbane and Leicester were chosen by a fixed rule. The publisher describes 124 of their fields. qsv 30 ran once with a local Gemma 4 E4B model. The author of the rules judged both.

| 124 described fields | Toolbox before | Toolbox after | qsv with the model |
|---|---|---|---|
| Right, a plain name shown as text included | about 60 | about 81 | 111 |
| Wrong or misleading | about 3 | about 4 | 13 |
| Left empty | 61 | 39 | 0 |

An earlier version of this table counted plain names for qsv only. That made the difference look larger than it is. The toolbox saw only the names here. It also reads field aliases, so its result in ArcGIS Pro is better than this table says, see specification 013.

- qsv remains ahead on meanings, because its model also reads the values and the other columns. The dictionary narrows the gap mostly by showing plain names.
- Ten of the fields still empty are budget columns with very long names, which the rules do not read. Others need the values, such as `obs_value`.
- qsv guessed wrong 13 times and gave no sign of it, for example "Oversight" for `ovl` (overlay). It took two to nine minutes for each table.
- qsv copied real last names from the burial table into its output. The toolbox hides that field.

## Acceptance

- The suite, the benchmark and the speed limit pass.
- A new unseen sample of 150 Latin and 150 Arabic names reaches at least 95% right in each group. Not met for Latin names when each new name counts once (90%), met when random fields count (97%). Arabic reached 95% on 60 names, because the set held no more. The project went ahead with this accuracy.
- No field that was hidden before is shown, except the two statistics above.
- The ArcGIS Pro smoke test passes with an Arabic field name and an Arabic alias.
- A format 1 exporter accepts a pair with the new basis.

## Out of scope

Arabic words written in Latin letters, Arabic output, an organization's own data dictionary, guessing from values, and any use of a language model in the toolbox.

### English names with an Arabic alias

This is the usual form of the databases that the toolbox is made for, so it was measured as its own group on 2026-12-26. 198 public ArcGIS layers with 965 different pairs of a name and an alias were set aside. 700 of them were read, in three random samples. The rules were frozen before each sample and corrected after it. The alias itself is the answer.

| Sample | Pairs | Empty before | Empty after | Wrong or misleading |
|---|---|---|---|---|
| First | 200 | 27 | 20 | about 6 |
| Second | 250 | 40 | 23 | about 4 |
| Third | 250 | 37 | 21 | 3 |

- Two of these fields hold the name of a person and were not hidden: the head of a household in the second sample and the person who filled in a form in the third. Both labels are hidden now.
- The meaning comes from the alias in 593 of the 965 pairs. It was 285 before the change.
- Names only: 19 English tables from other publishers have 209 described fields. 72 stayed empty before the corrections and 38 after them. With aliases it was 7 and 4. The corrections were made on the same tables, so the second figures are not a blind result.
- Long survey questions, rare plant names and place names stay untranslated.
- One person wrote the rules and judged the samples.
