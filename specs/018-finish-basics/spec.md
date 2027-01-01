# 018 · Finish the basics: hidden values, honest meanings, honest keys

Status: Approved, 2026-12-27. Built. The trial of 2027-01-01 missed four limits, see specification 019.

On 2026-12-27 the toolbox ran once on 74 layers and tables that nobody had used before. Independent reviewers said that the basics were not finished. This specification fixes what they named and nothing else.

## What the trial showed

| Measure, names and aliases | Limit | Real layers | Invented tables |
|---|---|---|---|
| Personal fields not hidden | no value shown | 2 of 20 | 49 of 162: 24 with a list of their values, 5 with a range |
| Wrong meanings | 2% | 8.5% of 1,008 | 19% to 23% of 106 |
| Right, of fields not hidden | 85% | 84.7% | 66.9% |
| Empty, of fields not hidden | 15% | 7.3% | 12.4% |
| Record keys found | 90%, none false | 21 of 29, 1 false | 3 of 12, 1 false |

The names of people were shown because the toolbox lists the values of every field that has few of them, unless it recognizes the field as personal. A longer list of names cannot close that gap.

## Requirements

### Values are shown only when the field is known to be harmless

- FR1. Show the values, the range or the median of a field only when it is one of these: a field with coded values or subtypes in the source, a yes or no field, a recognized category or place such as type, status or district, a recognized measurement, or the date of a record or an event. For every other field show the type, how many records are filled and how many different values there are, and the words "Values not shown".
- FR2. In a layer where a field with the name of a person is hidden, only the values of coded fields, subtypes and yes or no fields are shown.
- FR3. The form gets one tick for each field that shows its values after all. It is saved with the answers and lapses when the type or the alias of the field changes. A field that is flagged as personal has no tick.
- FR4. The rule holds for the description, both JSON files, the DCAT-AP and Croissant files, warnings and messages. Finding meanings, keys and links still uses the values in memory.
- FR5. The names from the trial that show a person, such as a military number or who entered, approved or signed something, are added to the rules for personal fields. This is the second safeguard and not the first.

### No confident guess

- FR6. An Arabic word with two readings gets a meaning only when the field name, the type, the values or the columns beside it support one. Examples are the words for reporter and amount, geologist and geological, number plate and panel, gathering and community, district and center. Otherwise the meaning stays empty and the label in the source is shown.
- FR7. When the name and the alias are both understood and say different things, and the values do not settle it, the meaning stays empty. **Check these** names the field. Built for kinds of value only: a date, a count, a size, a name, a code and a percentage. On the trial data 51 pairs shared no word, and 43 of them were synonyms that the judges had accepted, such as district and neighborhood.
- FR8. Values can refuse a meaning: a link without an address, an easting in degrees, a row number that is a text, a percentage of completion above 100.
- FR9. A distance inside a name, as in "population within 5 km", is not the unit of the field. An area in square kilometers gets that unit. `Min_` beside hours and seconds is a minute.
- FR10. A name that only repeats a cut word, an unexplained short form or a word in another language gets no meaning. A plain English name may stay, and the output says that it comes from the name.
- FR11. An adjective stays with its own word: "primary type of the volcano" and not "type of primary volcano".

### Honest keys

- FR12. A row number of the publisher, such as `stat_objid`, and the number of a decision or an official order are never the key. They can still link two tables. An order for work, a purchase, a change and the like keeps its number as the key.
- FR13. A hidden field takes part in the search. When it identifies each record, the text names the field and says that its values are hidden. The profile keeps its format and does not mark it.
- FR14. When no key is found, the text says that the key may need more than one field.

## What the author loses

On the real layers of the trial, 727 public fields had a list or a range. The finished rule keeps 194 of them and withholds 533 (73%), for example unexplained codes and names of roads. The first estimate of this specification was 275. It did not count FR2, and the review showed that judging one word of a label lets names through, so now every word must be known. The author gets them back with one tick each. None of the 29 invented personal fields with values shows them. The military number is withheld as well.

## Acceptance

- Each fault above is a test with invented data.
- At least 150 new invented personal fields hold a marker. No marker stands in any file, message or log, with aliases and with names only.
- A run in ArcGIS Pro 3.8 with whole tables: correct a meaning, tick a field, save, open again, run again and cancel. Source rows and saved answers stay as they were.
- Old answers and profiles still open, and the existing reader accepts the new files.
- The speed stays within [PERFORMANCE.md](../../PERFORMANCE.md).
- One new blind trial on at least 40 real layers that nobody has used, half of them with English names and Arabic aliases. Fixed before the run: no marker shown, wrong at most 2%, right at least 85%, empty at most 15%, keys found at least 90% and none false, public fields hidden by mistake at most 5%. Meanings that only repeat the name are counted apart. Judges are two models that did not write the rules, and a third settles differences.
- If a value still leaks in a second trial, lists of values are removed from the files, except for coded fields.

## Not included

A search for keys made of several fields, a larger dictionary, query layers, a meaning for a field called AREA, imagery and every other new feature. Public fields that are hidden by mistake (51 in the trial) are measured but not reduced here, because each wider exception has caused faults before.
