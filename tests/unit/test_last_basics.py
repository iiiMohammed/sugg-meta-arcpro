# SPDX-License-Identifier: Apache-2.0
"""Ticks, keys, record numbers and corrected meanings, each with invented data. Other files cover the tick in the form."""
import pytest

from metadata_author import mdgen


def described(columns, rows, name="Ponds", **answers):
    """Describe a layer. A column is its name, type and, when it has one, its alias."""
    fields = mdgen.profile([(column[0], column[2] if len(column) > 2 else column[0], column[1], None) for column in columns], iter(rows))
    layer = {"name": name, "count": len(rows), "geometry": "points", "filtered": False, "joined": False, "empty_shapes": 0, "notes": [], "fields": fields}
    mdgen.suggest_fields([layer], answers=answers)
    return layer


def meaning(field, layer="Ponds"):
    return mdgen.meaning_basis({}, layer, field)[0]


def read(name, alias, *values, kind="String"):
    return described([(name, kind, alias)], [(value,) for value in values])["fields"][0]


@pytest.mark.parametrize("name", ["OBJECTID_12", "FID_1", "objectid_1_2"])
def test_a_copied_row_number_has_a_meaning_only_when_no_value_repeats(name):
    assert meaning(read(name, name, 1, 2, 3, kind="Integer")) == "Row number from an earlier source"
    assert meaning(read(name, name, 1, 2, 2, kind="Integer")) == ""
    assert meaning(read(name, name, 1, None, 2, kind="Integer")) == ""


@pytest.mark.parametrize("name,alias,expected", [
    ("TREE_No", "\u0639\u062f\u062f \u0627\u0644\u0623\u0634\u062c\u0627\u0631", "Number of trees"),
    ("lake", "\u0645\u0633\u0627\u062d\u0629 \u0627\u0644\u0628\u062d\u064a\u0631\u0629", "Area of the lake"),
    ("Green", "\u0646\u0633\u0628\u0629 \u0627\u0644\u062a\u0634\u062c\u064a\u0631", "Percentage of tree planting"),
    ("rent", "\u0633\u0639\u0631 \u0627\u0644\u0625\u064a\u062c\u0627\u0631/\u06452", "Price of rent per square meter"),
])
def test_the_alias_keeps_its_count_share_area_and_price(name, alias, expected):
    assert meaning(read(name, alias, 10.5, 12.0, kind="Double")) == expected


@pytest.mark.parametrize("alias", ["sde.GIS.Ponds.depth_x", "Pond_zq_tt_old_new_9_b", "Field", "Layer", "Code"])
def test_a_raw_alias_is_no_meaning(alias):
    assert meaning(read("zq", alias, "a", "b")) == ""


@pytest.mark.parametrize("name,alias,expected", [
    ("Lamps", "\u0646\u0633\u0628\u0629 \u0627\u0644\u0645\u0646\u0627\u0632\u0644 \u0627\u0644\u062a\u064a \u062a\u0633\u062a\u0639\u0645\u0644 \u0642\u0646\u0627\u062f\u064a\u0644 \u0642\u062f\u064a\u0645\u0629 \u0641\u064a \u0627\u0644\u0623\u062d\u064a\u0627\u0621", ""),
    ("Lamps", "\u0645\u0633\u0627\u062d\u0629 \u0642\u0633\u0628\u0646\u0637\u0627", ""),
    ("Lamp_percent", "\u0646\u0633\u0628\u0629 \u0642\u0633\u0628\u0646\u0637\u0627", "Percentage of lamp"),
])
def test_one_word_of_the_name_does_not_stand_in_for_an_unread_share_or_area(name, alias, expected):
    assert meaning(read(name, alias, 1.5, 2.5, kind="Double")) == expected


def test_a_field_of_web_addresses_is_a_link_about_its_subject():
    links = [f"https://ponds.example/{number}" for number in range(4)]
    assert meaning(read("plan", "\u0627\u0633\u062a\u0639\u0645\u0627\u0644\u0627\u062a \u0627\u0644\u0623\u0631\u0627\u0636\u064a", *links)) == "Web link: land uses"


@pytest.mark.parametrize("name,alias,expected", [
    ("a1", "\u0646\u0642\u0644 \u0645\u0644\u0643\u064a\u0629", "Ownership transfer"),
    ("a2", "\u0628\u064a\u0648\u062a \u0645\u062d\u0645\u064a\u0629", "Greenhouses"),
    ("a3", "\u0623\u062d\u062c\u0627\u0645 \u0645\u0631\u0648\u0631\u064a\u0629", "Traffic volumes"),
    ("a4", "\u0627\u0644\u0643\u062b\u0627\u0641\u0629 \u0627\u0644\u0633\u0643\u0627\u0646\u064a\u0629 \u0627\u0644\u0639\u0627\u0645\u0629", "Overall population density"),
    ("a5", "\u062d\u0627\u0644\u0629 \u0645\u0637\u0631\u064a\u0629", "Rain event"),
    ("a6", "\u0631\u0633\u0645", ""),
    ("a7", "\u062f\u0641\u0639\u0629", ""),
])
def test_corrected_words(name, alias, expected):
    assert meaning(read(name, alias, "x", "y")) == expected


@pytest.mark.parametrize("name", ["Gov_Name", "zq_name"])
def test_a_name_over_whole_numbers_is_a_code_and_stays_hidden(name):
    field = read(name, "\u0627\u0633\u0645 \u0627\u0644\u0645\u062d\u0627\u0641\u0638\u0629", 19, 21, 21, kind="Integer")
    assert meaning(field) == "Code for the governorate (the source has no list of the codes)"
    assert field["values_withheld"] and "range" not in field and "values" not in field


def test_a_name_over_whole_numbers_of_people_stays_personal():
    assert read("emp_name", "\u0627\u0633\u0645 \u0627\u0644\u0645\u0648\u0638\u0641", 19, 21, 21, kind="Integer")["personal"]


def test_a_name_that_says_something_else_gets_no_code():
    assert "Code for" not in meaning(read("Road_name", "\u0627\u0633\u0645 \u0627\u0644\u0645\u062d\u0627\u0641\u0638\u0629", 19, 21, kind="Integer"))


def test_a_gov_field_alone_stays_open():
    assert meaning(read("gov", "gov", "North", "South")) == ""


def key(columns, rows, name="Ponds"):
    return [field["name"] for field in described(columns, rows, name)["fields"] if field.get("key")]


@pytest.mark.parametrize("name", ["DISTRICTNO", "LAND_CODE", "STREET_CODE", "zone_no", "parcelno"])
def test_the_number_of_a_feature_is_the_key_when_no_value_repeats(name):
    rows = [(f"{number:04}", number % 7) for number in range(120)]
    columns = [(name, "String"), ("depth", "Double")]
    assert key(columns, rows) == [name]
    assert not key(columns, [*rows[:-1], rows[0]]) and not key(columns, [*rows[:-1], (None, 1)])


@pytest.mark.parametrize("name", ["HOUSENO", "BUILDINGNO", "FLOORNO", "ZONESNO"])
def test_a_number_that_can_start_again_or_count_is_no_clear_key(name):
    assert not key([(name, "Integer"), ("depth", "Double")], [(number, 1.5) for number in range(5, 25)])


def tens(start, count=120):
    """Invented numbers of ten digits that begin like the number of a person."""
    return [str(start + 7919 * number) for number in range(count)]


def test_a_marker_between_record_numbers_rules_out_the_key():
    values = tens(1000000001)
    for marked in (["N/A", "N/A", *values], [*values, "N/A", "N/A"], [*values, "N/A"]):
        assert not key([("QUAKE_ID", "String"), ("depth", "Double")], [(value, 1.5) for value in marked])


@pytest.mark.parametrize("name", ["QUAKE_ID", "tsunami_no"])
def test_the_number_of_an_event_is_a_key_and_its_values_stay_hidden(name):
    layer = described([(name, "String"), ("depth", "Double")], [(value, 1.5) for value in tens(1000000001)])
    field = layer["fields"][0]
    assert field["personal"] is False and field["key"] and field["values_withheld"]
    assert "range" not in field and "values" not in field and "1000000001" not in repr(field)
    assert "1000000001" not in mdgen.description({}, [layer])


def test_a_record_number_is_personal_when_most_values_look_like_one():
    few = [*tens(1000000001, 20), *(f"{number:06}" for number in range(100))]
    assert read("unique_id", "unique_id", *few)["personal"] is False
    assert read("unique_id", "unique_id", *tens(1000000001))["personal"]
    assert read("national_id", "national_id", *few)["personal"]


def test_an_event_number_with_an_address_is_personal():
    assert read("QUAKE_ID", "QUAKE_ID", "1000000001", "1000007920", "ann@example.invalid")["personal"]
    assert read("QUAKE_ID", "QUAKE_ID", "ann@example.invalid", "1000000001")["personal"]


def test_the_metadata_says_when_the_author_chose_to_show_values():
    rows = [("Lark",), ("Finch",)]
    layer = described([("memo", "String")], rows)
    other = described([("memo", "String")], rows, "Wells")
    clean = "No personal fields were found"
    ticks = {"Ponds/memo": mdgen.exposure.ticket(layer["fields"][0])}
    chose = "The author chose to show the values of memo"
    text = mdgen.layer_text({"purpose_en": "Birds.", "shown_values": ticks}, layer)["description"]
    assert chose in text and clean not in text
    text = mdgen.layer_text({"purpose_en": "Birds.", "shown_values": ticks}, other)["description"]
    assert "The author chose" not in text and clean in text
    text = mdgen.description({"purpose_en": "Birds.", "shown_values": ticks}, [layer, other])
    assert "chose to show the values of memo in Ponds" in text and clean not in text
    assert clean in mdgen.description({}, [layer, other])


@pytest.mark.parametrize("name,alias", [
    ("OBJECTID_1", "Household income"), ("OBJECTID_1", "Parcel number"), ("FID_1", "Number of trees")])
def test_an_alias_that_says_something_else_wins_over_a_copied_row_number(name, alias):
    field = read(name, alias, 40000, 40037, 40074, kind="Integer")
    assert meaning(field) == alias
    assert alias == "Number of trees" or "range" not in field


@pytest.mark.parametrize("values", [["1", "2", "2"], ["1", None, "2"]])
def test_a_copied_row_number_stored_as_text_needs_another_value_in_each_record(values):
    assert meaning(read("FID_1", "FID_1", *values)) == ""
    assert meaning(read("FID_1", "FID_1", "BRO-1", "BRO-2", "BRO-3")) == ""
    assert meaning(read("FID_1", "FID_1", "1", "2", "3")) == "Row number from an earlier source"


def test_too_many_rows_to_compare_do_not_count_as_repeated(monkeypatch):
    monkeypatch.setattr(mdgen, "_MAX_KEYS", 50)
    assert meaning(read("FID_1", "FID_1", *range(80), kind="Integer")) == "Row number from an earlier source"


@pytest.mark.parametrize("name,alias", [
    ("TREENO", "No. of trees"), ("TREENO", "TREENO"), ("LAMPNO", "LAMPNO"), ("PARCELNO", "Age"), ("ZONENO", "\u0639\u062f\u062f \u0642\u0633\u0628\u0646\u0637\u0627"),
    ("STREET_CODE", "\u0631\u0642\u0645 \u0627\u0644\u0645\u0646\u0632\u0644"), ("street_id", "House number"), ("STREET_CODE", "Street type"), ("ZONENO", "How many zones"),
    ("DISTRICTNO", "\u0639\u062f\u062f \u0627\u0644\u0623\u062d\u064a\u0627\u0621")])
def test_a_count_is_no_key(name, alias):
    layer = described([(name, "Integer", alias)], [(number,) for number in range(1, 121)])
    assert not any(field.get("key") for field in layer["fields"])


@pytest.mark.parametrize("name,alias,expected", [
    ("WATER_BODY", "\u0645\u0633\u0637\u062d \u0645\u0627\u0626\u064a", "Water body"),
    ("BEDROOMS", "\u0639\u062f\u062f \u063a\u0631\u0641 \u0627\u0644\u0646\u0648\u0645", "Bedrooms"),
    ("PMT_DATE", "\u062a\u0627\u0631\u064a\u062e \u0627\u0644\u062f\u0641\u0639\u0629", "Date of the payment"),
    ("LICENSE_AMT", "\u0631\u0633\u0645 \u0627\u0644\u062a\u0631\u062e\u064a\u0635", "Fee of the license"),
])
def test_a_body_a_count_and_a_measure_keep_the_meaning_of_the_name(name, alias, expected):
    assert meaning(read(name, alias, "x", "y")) == expected


@pytest.mark.parametrize("kind", ["BigInteger", "Double"])
def test_a_record_number_like_that_of_a_person_gives_no_median_and_closes_its_neighbours(kind):
    values = [1, 2, 1000000007, 90000000000001, 90000000000002]
    layer = described([("DISTRICT_ID", kind), ("height_m", "Double")], [(value, 3.5 + place) for place, value in enumerate(values)])
    district, height = layer["fields"]
    assert district["personal"] is False and district["distinct"] == 5
    assert height["values_withheld"] and "range" not in height
    # ArcGIS computes the median after the scan. No text may show it.
    district["stats"] = {"median": 1000000007.0, "unique": 5}
    mdgen.exposure.withhold(layer, lambda field: ("Identifier of the district", "name rule"), {"DISTRICT_ID": mdgen.exposure.ticket(district)})
    assert "stats" not in district and "1000000007" not in repr(layer)


def test_markers_do_not_hide_that_most_numbers_look_like_people():
    values = [*tens(1000000001, 100), *["N/A"] * 101]
    assert read("unique_id", "unique_id", *values)["personal"] and read("unique_id", "unique_id", *reversed(values))["personal"]


def test_the_tick_of_a_hidden_record_number_shows_nothing():
    layer = described([("QUAKE_ID", "String")], [(value,) for value in tens(1000000001, 5)])
    ticks = {"shown_values": {"Ponds/QUAKE_ID": mdgen.exposure.ticket(layer["fields"][0])}}
    assert not mdgen.chosen(ticks, layer)
    for text in (mdgen.description({"purpose_en": "Shaking.", **ticks}, [layer]), mdgen.layer_text({"purpose_en": "Shaking."}, layer)["description"]):
        assert "look like the number of a person are not shown" in text and "No personal fields" not in text


def test_a_house_number_under_the_name_of_a_street_is_no_key():
    layer = described([("street_id", "String", "House number")], [(f"{number:03}",) for number in range(130)])
    assert not layer["fields"][0].get("key")


@pytest.mark.parametrize("name", ["GlobalID_1", "ORIG_FID", "FID_CODE"])
def test_codes_of_one_form_stay_a_key_under_the_name_of_a_row_number(name):
    assert key([(name, "String")], [(f"BRO-{number:03}",) for number in range(130)]) == [name]


def test_a_marker_among_copied_row_numbers_leaves_no_meaning(monkeypatch):
    assert meaning(read("OBJECTID_1", "OBJECTID_1", *map(str, range(1, 120)), *["N/A"] * 20)) == ""
    assert meaning(read("FID_1", "FID_1", *map(float, range(1, 120)), *[-999.0] * 20, kind="Double")) == ""
    monkeypatch.setattr(mdgen, "_MAX_KEYS", 50)
    assert meaning(read("FID_1", "FID_1", *range(80), None, kind="Integer")) == ""


@pytest.mark.parametrize("values", [[1, 2, 3], [1, 2, 2]])
def test_a_definition_in_the_source_wins_over_a_copied_row_number(values):
    fields = mdgen.profile([("FID_1", "FID_1", "Integer", None)], [(value,) for value in values])
    fields[0]["_definition"] = ("Identifier of the parcel",) * 2
    mdgen.suggest_fields([{"name": "Ponds", "fields": fields}])
    assert meaning(fields[0]) == "Identifier of the parcel"


@pytest.mark.parametrize("alias,expected", [
    ("Number_of_trees_in_the_park", "Number of trees in the park"), ("Average_depth_of_the_water_body", "Average depth of the water body"),
    ("Number_of_trees_in_the_park_1_", ""), ("Nmbr_of_trs_in_the_prk", "")])
def test_a_long_alias_with_underscores_must_read_as_english(alias, expected):
    assert meaning(read("zq", alias, "x", "y")) == expected
