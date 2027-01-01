# 019 · Last batch of the basics

Status: Approved, 2027-01-01

On 2027-01-01 the toolbox ran once on 45 real layers and 16 invented tables that nobody had used. No personal value was shown and no key was false, but four limits were missed, and independent reviewers said that the basics were not finished. A run by hand through the form in ArcGIS Pro 3.8 showed that the tick needed a warning. One last batch of fixes and then a full new trial follow. This specification is that batch. The list is closed: nothing is added to it while it is built.

## What the trial showed

| Measure, real layers | Limit | Result |
|---|---|---|
| Wrong, of the meanings shown | 2% | 7.0% (52 of 742) |
| Right, of the fields not hidden | 85% | 74.4% (688 of 925) |
| Empty, of the fields not hidden | 15% | 19.8% (183 of 925) |
| Keys of one field found | 90%, none false | 13 of 21, none false |

## Requirements

### The tick that shows values warns first

- FR1. When the author ticks a field to show its values, the form warns at once. The warning names the layer, the field and its alias, and says that the tool cannot tell whether the values name people.
- FR2. Each run names the fields whose values it shows because of a tick, also when the tick is an old one. The text that no personal fields were found does not stand in the metadata of a layer with such a field. It says instead that the author chose to show the values.

### Fewer wrong meanings

- FR3. A system field with a suffix from a join, such as `OBJECTID_12` or `FID_1`, is a row number from an earlier source only when each record has another value. Otherwise it has no meaning.
- FR4. "Number of", "percentage of" and "area of" in an alias stay in the meaning, also when the name ends in `No`. "Price/m2" is a price per square meter.
- FR5. A path of a database, a name joined with underscores that is not plain English, and a bare `Field`, `Layer` or `Code` are not a meaning.
- FR6. When the alias begins with a count, a share or an area, and the tool cannot read the rest, a name that says nothing of it does not stand in for it. The meaning stays empty. Other unread aliases keep the meaning of the name: on the layers of the second trial, leaving all of them empty would have lost about 45 right meanings to remove 7 wrong ones.
- FR7. A field whose values are web addresses is a web link about its subject.
- FR8. The words that the trial proved wrong are corrected, and no others are added. Examples are transfer read as transport, general read as public, greenhouse read as protected house, and traffic volumes read as sizes. A word that stays open without its context gives no meaning.

### Fewer needless gaps

- FR9. A clear name and alias keep their meaning when the values are codes. The output adds that the field holds codes and that the list of codes is not available. It does not add this when the source has the labels.

### Keys

- FR10. `DISTRICTNO`, `LAND_CODE` and `STREET_CODE`, and names built the same way from a kind of place, can be the key when each record has another value. When `LAND_ID` beside `LAND_CODE` also differs in every record, `LAND_ID` is still named, because the data does not say which one people use, and `stop_id` is the key of bus stops.
- FR11. A record number such as `unique_id` or `QUAKE_ID` is not hidden as personal without other evidence. Other evidence is a label for people, an address or an account among the values, or, except for the number of an event, that most of its values look like numbers of people. This changes only whether it can be the key. Its values are still not shown.

### Words in the form

- FR12. The message about missing meanings names the fields, and it does not say "no meaning" about a meaning that only repeats the name.
- FR13. The help of the tool and of each entry shows its text in ArcGIS Pro.

## Acceptance

- Each requirement has a test with invented data, and a fault of the trial is never copied from real data.
- On the layers of both trials, compared with main: no right meaning becomes wrong, no value is shown that main hides, and no false key appears. These layers are read, so they give no score.
- No marker of an invented personal value stands in any output before the author ticks its field.
- In ArcGIS Pro 3.8: the smoke test, the speed run, and the form by hand with a tick on a field that holds invented names.
- One full blind trial with new data and the same limits as the last one. At least 40 real layers, at least half of the fields with English names and Arabic aliases, and keys written before the run. At least 10 layers run inside ArcGIS Pro with all their rows and coded domains. Results for Arabic aliases are reported on their own.

## After the trial

This is the last round of rules for the basics. If a limit is missed again, the figures are written into the known limits, and then the next step is decided. No further batch of words follows.

## Not included

A larger dictionary, more languages, keys made of several fields, looser proof for small layers, a search in the form, AI suggestions, imagery and every other new feature.
