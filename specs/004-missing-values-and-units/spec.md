# 004 · Missing values and units

Status: Approved, 2026-12-23

A person or AI assistant that reads the metadata can tell real numbers from placeholders such as `-999`, and can see the unit of more fields.

## Problem

Measured with the open data benchmark:

1. All 26 known placeholders are treated as real values. An elevation field with `-999.9` for "not measured" is described as starting at -999.9 m. A date field with `9999-12-31` stretches the time span of the whole map.
2. Only 2 of 116 fields get the right unit. The tool reads a unit only from a few endings such as `_km2`. It misses `AREASQKM`, `lengthkm` and `Depth (m)`. It also reads `MED_AGE_M`, the median age of males, as metres.

## Rule for both parts

A wrong guess is worse than no answer. When the evidence is weak, keep the value as a real value and leave the unit empty.

## Missing values

- FR1. Look for a fixed list of placeholders: negative numbers made of nines (`-99`, `-999`, `-9999`, `-999.9`), the lowest values of common number types, `999.9` and `99.99`, `N/A` and similar text, `NA`, and the dates 1899-12-30, 1900-01-01, 1970-01-01 and 9999-12-31.
- FR2. Accept one only when the other values support it:

| Placeholder | Evidence needed |
|---|---|
| `-999` and lower | Every other value is above half of it |
| `-99`, `-99.9` | No other value is negative. A single occurrence also needs the same placeholder in another field of the table. Never in a coordinate field |
| `999.9`, `99.99` | It repeats and every other value is below a tenth of it. Never in a price or cost field |
| `N/A`, `NULL`, `NaN` | None |
| `NA` | The field has no other short capital codes, because `NA` is also Namibia and North America |
| 9999-12-31 | None |
| Other dates | It repeats and every other date is at least 10 years later |
| Latitude 0 with longitude 0 | Both fields have the same number of zeros and no other value near zero |
| The only value in a field | The same placeholder in another field of the table, or a repeated `-999` or lower |

- FR3. Never treat a code that has a domain or subtype label as a placeholder. Never treat whole numbers such as 999 or 9999 as placeholders, because real counts and codes reach them.
- FR4. Keep accepted placeholders out of `range`, `values`, `codes`, `distinct`, `longest` and the map's time span. Do not report a median or outliers for such a field, because ArcGIS calculates them with the placeholder included.
- FR5. Save them in a new key, for example `"missing": [{"value": -999.9, "count": 11}]`, and show `no value: -999.9 (11)` in the field table. Leave the key out for personal fields.
- FR6. Keep `filled` unchanged. It still counts every stored value, including placeholders.
- FR7. Never change source rows.

## Units

- FR8. Suggest a unit only when the field name or alias states it. Accept a unit in brackets (`Depth (m)`), a separate last word (`WIND_KTS`, `Length Miles`) and a joined ending after a quantity (`lengthkm`, `areaacres`).
- FR9. Read short endings such as `_m`, `_in` and `_ms` only beside a quantity they can measure. `height_m` is metres. `MED_AGE_M` has no unit.
- FR10. Use the square unit when the name says area: `area_in_meters` is m².
- FR11. Leave the unit empty for a ratio such as `price_m2` or `cost_per_km`. The one exception is population by area, such as `POP00_SQMI`, which is people/mi².
- FR12. Suggest degrees for a decimal latitude or longitude field. A short name such as `lat` also needs its partner in the same table.
- FR13. Drop a suggested unit that the values contradict: a latitude above 90, or a percentage that never exceeds 1.
- FR14. Suggest units for number fields only. An author's unit always wins.
- FR15. Do not guess from general knowledge. `TEMP`, `elevation` and `depth` stay empty because the unit differs between publishers.

## Compatibility

Keep `format` at 1 and raise the tool version to 008. `missing` is the only new key. For a field with a placeholder, the existing keys in FR4 change on purpose. Some fields also gain or lose a suggested unit. Everything else stays the same.

## Evidence from a trial

A trial version was built outside the repository to test these rules. It is not part of this change.

| Check | Main | Trial |
|---|---|---|
| Placeholders kept out of ranges and values | 0 of 26 | 25 of 26 |
| Right unit | 2 of 116 | 56 of 119 |
| Average of all checks | 50.8% | 62.6% |

- No other check changed.
- The total for units rose because the trial gave units to four Natural Earth fields that `expected.json` does not list: `LATITUDE`, `LONGITUDE`, `MIN_AREAKM` and `MAX_AREAKM`. The scorer counts them as wrong. Check them against the publisher's documentation, then add the correct ones.
- The remaining placeholder is `-99` in a field that also holds `-90`. The rules leave it alone on purpose.
- Real values that look like placeholders stayed: a pressure of 999.9, a temperature of 99.9 and the code `NA` for Namibia.
- The rules were written while looking at the benchmark, so its score favours them. As a separate check, the trial read 297 public datasets with 6,006 fields from another catalogue. It suggested 86 units and 2 placeholders. A read-through found one wrong pattern, in two fields: m² for emissions per m². The trial was corrected and those two names now stay empty. The catalogue was not read again.
- The trial made the Python part of the scan about 28% slower on 300,000 synthetic rows. Time in ArcGIS Pro was not measured.

## Result

Measured on 2026-12-23 with tool version 008.

- Benchmark: 25 of 26 placeholders and 58 of 119 units. The average is 62.7%. No other check changed.
- `LATITUDE` and `LONGITUDE` of the Natural Earth places were added to `expected.json`, because the layer uses WGS 84 degrees. No published unit was found for `MIN_AREAKM` and `MAX_AREAKM`, so the suggested km² still counts as wrong.
- A format 1 exporter accepted all 47 profiles. 122 of 164 exported files were identical. The other 42 belong to the 26 profiles with a new unit or placeholder. The differences that were read were the new units.
- ArcGIS Pro 3.8: the smoke test passed, with a placeholder in a Single field and in a Date field.
- Speed: 11% to 14% slower than main in repeated runs on 300,000 synthetic rows, without ArcPy.

## Acceptance

- The benchmark reaches at least 25 of 26 placeholders and 56 right units, with no other check below its baseline.
- Tests with invented data cover each row of the FR2 table, both accepted and refused, and each unit rule.
- A field without a placeholder gives the same profile as before, except its unit and `tool`.
- A format 1 exporter accepts a pair from the changed toolbox.
- The ArcGIS Pro smoke test passes on a licensed machine with a placeholder in a Single field and in a Date field.
- The Python part of the scan is at most 15% slower than main on the same rows.

## Out of scope

Units known only from a publisher's documentation, the unit of projected X and Y coordinates, converting units, placeholders typed by the author, and links between tables.
