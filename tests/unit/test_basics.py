# SPDX-License-Identifier: Apache-2.0
"""Check the meanings and keys of specification 018 with invented data."""
import pytest

from metadata_author import fieldrules, mdgen


def layer_of(columns, rows=(), title="Sites", extent=None):
    """Return the finished layer. A column is (name, alias, type)."""
    layer = {"name": title, "geometry": "points", "count": len(rows), "notes": [], "extent_wgs84": extent,
             "fields": mdgen.profile([(name, alias, kind, {}) for name, alias, kind in columns], iter(rows))}
    mdgen.suggest_fields([layer])
    return layer


def said(name, alias="", kind="String", values=(), extent=None):
    layer = layer_of([(name, alias, kind)], [(value,) for value in values], extent=extent)
    return mdgen.meaning_basis({}, layer["name"], layer["fields"][0])[0]


@pytest.mark.parametrize("alias,name,expected", [
    ("\u0627\u0633\u0645 \u0627\u0644\u0645\u0631\u0643\u0632", "CENTER_NAME", "Name of the center"), ("\u0627\u0633\u0645 \u0627\u0644\u0645\u0631\u0643\u0632", "DIST_NAME", "Name of the district"), ("\u0627\u0633\u0645 \u0627\u0644\u0645\u0631\u0643\u0632", "F1", ""),
    ("\u0648\u0635\u0641 \u0627\u0644\u0645\u0628\u0644\u063a", "F1", ""), ("\u0627\u0644\u0645\u0628\u0644\u063a", "AMOUNT", "Amount"), ("\u0644\u0648\u062d\u0629 \u0627\u0644\u0645\u0631\u0643\u0628\u0629", "F1", ""), ("\u0644\u0648\u062d\u0629 \u0627\u0644\u0645\u0631\u0643\u0628\u0629", "PLATE", "Plate of the vehicle"),
    ("\u0633\u0628\u0628 \u0627\u0644\u062a\u062c\u0645\u0639", "F1", ""), ("\u0633\u0628\u0628 \u0627\u0644\u062a\u062c\u0645\u0639", "GATHERING", "Reason of the gathering"),
    ("\u0627\u0644\u062e\u0631\u064a\u0637\u0629 \u0627\u0644\u062c\u064a\u0648\u0644\u0648\u062c\u064a", "F1", ""), ("\u0631\u0642\u0645 \u0627\u0644\u0645\u0642\u0627\u0637\u0639\u0629", "SECTOR_NO", "Sector number"), ("\u0627\u0633\u0645 \u0627\u0644\u0645\u062c\u0627\u0648\u0631\u0629", "NEIGHBORHOOD", "Neighborhood name"),
    ("\u0645\u0631\u0643\u0632 \u0635\u062d\u064a", "F1", "Health center"), ("\u0631\u0642\u0645 \u0645\u0645\u064a\u0632", "F1", "Unique number"), ("\u0627\u0644\u0637\u0631\u064a\u0642 \u0627\u0644\u0645\u0645\u064a\u0632", "F1", ""),
    ("\u0645\u0633\u0627\u062d\u0629 \u0627\u0644\u0623\u0631\u0636 \u0627\u0644\u0643\u0644\u064a\u0629", "F1", ""), ("\u062d\u0627\u0644\u0629 \u0627\u0644\u0628\u0646\u0627\u0621", "CONSTRUCTION_STATUS", "Status of the construction"),
])
def test_a_word_with_two_readings_needs_support(alias, name, expected):
    assert said(name, alias) == expected


def test_a_field_whose_name_is_such_a_word_stays_open():
    assert said("\u0627\u0644\u0645\u0631\u0643\u0632") == "" and said("\u0627\u0644\u062a\u062c\u0645\u0639") == ""


def test_the_values_choose_between_a_name_and_an_alias():
    # Year of construction, on a field of floors.
    layer = layer_of([("FLOOR_COUNT", "\u0633\u0646\u0629 \u0627\u0644\u0625\u0646\u0634\u0627\u0621", "Integer")], [(n,) for n in (1, 2, 5)])
    assert mdgen.meaning_basis({}, "Sites", layer["fields"][0])[0] == "Number of floors" and "FLOOR_COUNT" not in mdgen.check_box({}, layer)
    assert said("BLDG_NAME", "\u0639\u062f\u062f \u0627\u0644\u0623\u062f\u0648\u0627\u0631", "Integer", (1, 2)) == "Number of floors"


def test_a_name_and_an_alias_that_disagree_stay_open_and_are_listed():
    layer = layer_of([("FLOOR_COUNT", "\u0633\u0646\u0629 \u0627\u0644\u0625\u0646\u0634\u0627\u0621", "Integer")], [(1990,), (2004,)])
    assert mdgen.meaning_basis({}, "Sites", layer["fields"][0]) == ("", "")
    assert "FLOOR_COUNT: its name and its label in the source say different things" in mdgen.check_box({}, layer)
    written = {"fields": {"Sites/FLOOR_COUNT": {"meaning_en": "Year of construction"}}}
    assert "FLOOR_COUNT" not in mdgen.check_box(written, layer)


def test_two_words_for_one_thing_are_no_disagreement():
    assert said("DISTRICT_NAME", "\u0627\u0633\u0645 \u0627\u0644\u062d\u064a") == "Name of the neighborhood"


@pytest.mark.parametrize("name,kind,values,expected", [
    ("url", "String", ("1", "2"), ""), ("url", "String", ("https://example.org/a",), "Web link"), ("url", "String", (), "Web link"),
    ("fid", "String", ("a1", "a2"), ""), ("fid", "Integer", (1, 2), "Row number assigned by ArcGIS"),
    ("completion_percentage", "Double", (20.5, 161.9), ""), ("completion_percentage", "Double", (20.5, 90.0), "Completion percentage"),
    ("road_name", "Integer", (3, 4), ""),
])
def test_values_refuse_a_meaning(name, kind, values, expected):
    assert said(name, "", kind, values) == expected


def test_an_easting_in_degrees_is_a_longitude_only_inside_the_layer():
    alias, extent = "\u0627\u0644\u0627\u062d\u062f\u0627\u062b\u064a \u0627\u0644\u0634\u0631\u0642\u064a", [58.0, 23.0, 59.0, 24.0]
    assert said("XC", alias, "Double", (58.25, 58.5), extent) == "Longitude"
    assert said("XC", alias, "Double", (12.25, 13.5), extent) == ""
    assert said("XC", alias, "Double", (650000.5, 651000.5), extent) == "Easting"


def test_a_distance_in_a_name_is_no_unit():
    assert fieldrules.unit_of("Population_within_5_km", "", "Integer") == ""
    assert fieldrules.unit_of("AREA_KM2", "", "Double") == "km²" == fieldrules.unit_of("F1", "\u0627\u0644\u0645\u0633\u0627\u062d\u0629 (\u0643\u0645²)", "Double")


def test_min_beside_hours_and_seconds_is_a_minute():
    fields = layer_of([(name, "", "Integer") for name in ("Hr", "Min", "Sec")])["fields"]
    assert [field["suggested"]["meaning"] for field in fields] == ["Hour", "Minute", "Second"]


@pytest.mark.parametrize("name,alias,expected", [
    ("ucc_flag_", "UCC_FLAG_", ""), ("s_c_flats", "s/c flats", ""), ("level_1", "Level 1", ""), ("field_16", "", ""), ("number_of", "", ""),
    ("DateInterred", "", "Date interred"), ("RefNumberInter", "", ""), ("NonID", "", ""), ("Picnic_Are", "", ""), ("Eye_clinic", "", "Eye clinic"),
    ("Population_within_5_km", "Population within 5 km", "Population within 5 km"),
])
def test_a_name_that_explains_nothing_is_no_meaning(name, alias, expected):
    assert said(name, alias) == expected


def test_numbered_columns_need_a_list():
    fields = layer_of([(f"Rock_{n}", "", "String") for n in (1, 2, 3)])["fields"]
    assert [field["suggested"]["meaning"] for field in fields] == ["Rock 1", "Rock 2", "Rock 3"]


def test_aliases_in_another_language_leave_the_name():
    fields = [("country", "Pays"), ("postal_code", "Code postal"), ("city", "Municipalité"), ("street", "Nom de la rue"), ("kind", "Catégorie")]
    layer = layer_of([(name, alias, "String") for name, alias in fields])
    assert "Pays" not in repr([mdgen.meaning_basis({}, "Sites", field) for field in layer["fields"]])
    assert "Code postal" not in repr([mdgen.meaning_basis({}, "Sites", field) for field in layer["fields"]])


def test_an_adjective_stays_with_its_word():
    assert said("Primary_Volcano_Type") == "Primary type of the volcano"
    assert said("Primary_School_Type") == "Type of primary school"


@pytest.mark.parametrize("name", ["stat_objid", "SRC_OBJECTID", "DEC_NO", "decision_number"])
def test_a_row_number_or_a_decision_is_no_key(name):
    layer = layer_of([(name, "", "Integer"), ("kind", "", "String")], [(n, "a") for n in range(200)])
    assert not any(field.get("key") for field in layer["fields"]) and mdgen.NO_KEY in mdgen.layer_facts({}, layer)


@pytest.mark.parametrize("alias", ["\u0631\u0642\u0645 \u0627\u0644\u0642\u0631\u0627\u0631", "\u0631\u0642\u0645 \u0627\u0644\u0623\u0645\u0631"])
def test_the_arabic_number_of_a_decision_is_no_key(alias):
    for kind, form in (("Integer", int), ("String", "D-{:04}".format)):
        layer = layer_of([("K1", alias, kind)], [(form(n),) for n in range(200)])
        assert not layer["fields"][0].get("key")


def test_a_hidden_field_that_identifies_each_record_is_named():
    rows = [(1000000000 + n, "a") for n in range(5)]
    layer = layer_of([("national_id", "", "Integer"), ("kind", "", "String")], rows)
    text = mdgen.layer_facts({}, layer)
    assert "national_id has another value in each record. It is personal, so its values are hidden." in text and mdgen.NO_KEY not in text
    assert not layer["fields"][0].get("key") and "100000000" not in repr(layer)
    # With a repeated value it is no key.
    layer = layer_of([("national_id", "", "Integer"), ("kind", "", "String")], [*rows, rows[0]])
    assert mdgen.NO_KEY in mdgen.layer_facts({}, layer)


def test_a_refused_reading_still_closes_the_fields_beside_a_person():
    for name in ("student_1", "victim_1", "buyer_1"):
        layer = layer_of([(name, "", "String"), ("district", "", "String"), ("depth_m", "", "Double")], [("Zed Quux", "North", 4.5), ("Ann Bree", "South", 2.5)])
        assert "North" not in repr(layer) and "4.5" not in repr(layer) and not any(key.startswith("_") for field in layer["fields"] for key in field if key != "_open")


@pytest.mark.parametrize("name,alias,kind,expected", [
    ("AREA_NAME", "\u0627\u0633\u0645 \u0627\u0644\u0645\u0646\u0637\u0642\u0629", "String", "Name of the region"),
    ("AREA_CODE", "\u0631\u0645\u0632 \u0627\u0644\u0645\u0646\u0637\u0642\u0629", "Integer", "Code of the region"),
    ("CNTR_NAME", "\u0627\u0633\u0645 \u0627\u0644\u0645\u0631\u0643\u0632", "String", "Name of the center"),
    ("F1", "\u0627\u0644\u0645\u0633\u0627\u0641\u0629 \u0644\u0644\u0645\u0631\u0643\u0632", "Double", ""),
    ("F1", "Height (m)", "Double", "Height (m)"), ("F1", "Non-residential area", "Double", "Non-residential area"), ("F1", "Pin code", "String", "Pin code"),
    ("link_length", "", "Double", "Link length"), ("YEAR_TO_DATE", "", "Integer", "Year to date"),
    ("F1", "\u0627\u0633\u0645 \u0627\u0644\u0645\u0631\u0643\u0632 \u0627\u0644\u062b\u0642\u0627\u0641\u064a", "String", "Name of the cultural center"),
    ("F1", "\u0627\u0644\u0648\u0636\u0639 \u0627\u0644\u0642\u0627\u0646\u0648\u0646\u064a", "String", "Legal status"),
    ("F1", "\u0645\u0628\u0644\u063a \u0627\u0644\u0645\u062e\u0627\u0644\u0641\u0629", "Double", "Amount of the violation"), ("year_level", "", "Integer", "Year level"),
    ("Primary_Election_Type", "", "String", "Type of primary election"),
])
def test_a_clear_meaning_stays(name, alias, kind, expected):
    values = (1.5, 3.5) if kind == "Double" else (1, 3) if kind == "Integer" else ()
    layer = layer_of([(name, alias, kind)], [(value,) for value in values])
    assert mdgen.meaning_basis({}, "Sites", layer["fields"][0])[0] == expected and "say different" not in mdgen.check_box({}, layer)


def test_two_foreign_aliases_leave_the_english_ones():
    layer = layer_of([("F1", "Barrio", "String"), ("F2", "Calle", "String"), *((f"F{n}", alias, "String") for n, alias in enumerate(
        ("Construction date", "Building height", "Roof type", "Land use", "Zone code"), 3))])
    assert [mdgen.meaning_basis({}, "Sites", field)[0] for field in layer["fields"][2:]] == ["Construction date", "Building height", "Roof type", "Land use", "Zone code"]
    # Also where the foreign labels are a third of all.
    layer = layer_of([(f"F{n}", alias, "String") for n, alias in enumerate(("Barrio", "Calle", "Construction date", "Roof type", "Land use", "Zone code"))])
    assert [mdgen.meaning_basis({}, "Sites", field)[0] for field in layer["fields"]] == ["", "", "Construction date", "Roof type", "Land use", "Zone code"]


def test_a_decision_number_still_links_two_tables():
    decisions = layer_of([("decision_no", "", "Integer")], [(n,) for n in range(1, 30)], "Decisions")
    permits = {"name": "Permits", "geometry": "table", "count": 40, "notes": [], "fields": mdgen.profile(
        [("permit_no", "", "Integer", {}), ("decision_no", "", "Integer", {})], iter([(n, n % 29 + 1) for n in range(500, 540)]))}
    decisions["fields"] = mdgen.profile([("decision_no", "", "Integer", {})], iter([(n,) for n in range(1, 30)]))
    mdgen.suggest_fields([decisions, permits])
    assert permits.get("links") and not decisions["fields"][0].get("key")


def test_the_alias_of_a_decision_outweighs_the_name():
    alias = "\u0631\u0642\u0645 \u0627\u0644\u0642\u0631\u0627\u0631"
    assert not layer_of([("REF_NO", alias, "Integer")], [(n,) for n in range(200)])["fields"][0].get("key")
    assert not layer_of([("stat_objid", "", "String")], [(f"A-{n:04}",) for n in range(200)])["fields"][0].get("key")
    order = "\u0631\u0642\u0645 \u0623\u0645\u0631 \u0627\u0644\u0639\u0645\u0644"
    assert layer_of([("F1", order, "String")], [(f"W-{n:04}",) for n in range(200)])["fields"][0].get("key")


@pytest.mark.parametrize("name,kind,values", [
    ("ref_no", "String", ["N/A", "N/A", "0501112223", "0501112224"]), ("facility_id", "Integer", [-999, -999, 1012345678, 1012345679]),
    ("remarks", "String", ["call 0501112223", *(f"note {n}" for n in range(150))]),
])
def test_only_a_clean_identifier_is_called_different_in_each_record(name, kind, values):
    assert "another value in each record" not in mdgen.layer_facts({}, layer_of([(name, "", kind)], [(value,) for value in values]))


def test_an_area_within_something_keeps_its_unit():
    assert fieldrules.unit_of("area_within_park_m2", "", "Double") == "m\u00b2"


@pytest.mark.parametrize("name,alias,kind,value", [
    ("REP_NAT", "\u062c\u0646\u0633\u064a\u0629 \u0627\u0644\u0645\u0628\u0644\u063a", "String", "Xlandia"), ("SAL", "\u0631\u0627\u062a\u0628 \u0627\u0644\u062c\u064a\u0648\u0644\u0648\u062c\u064a", "Double", 9000.5),
    ("SAL", "\u0631\u0627\u062a\u0628 \u0645\u062f\u064a\u0631 \u0627\u0644\u0645\u0631\u0643\u0632", "Double", 9000.5),
])
def test_a_refused_reading_about_people_closes_the_fields_beside_it(name, alias, kind, value):
    layer = layer_of([(name, alias, kind), ("district", "", "String"), ("depth_m", "", "Double")], [(value, "North", 4.5), (value, "South", 2.5)])
    assert "North" not in repr(layer) and "4.5" not in repr(layer) and str(value) not in repr(layer)


@pytest.mark.parametrize("alias", ["\u0628\u064a\u0627\u0646\u0627\u062a \u0627\u0644\u062c\u064a\u0648\u0644\u0648\u062c\u064a", "\u0627\u0644\u0645\u0639\u0644\u0645 \u0627\u0644\u0645\u0645\u064a\u0632"])
def test_an_alias_with_two_readings_keeps_the_values_closed(alias):
    # The name gives a harmless meaning, but the alias can say that these are people.
    layer = layer_of([("STATUS", alias, "String"), ("city", "", "String")], [("Zed Quux", "a"), ("Ann Bree", "b"), ("Zed Quux", "c")])
    assert "Quux" not in repr(layer)


def test_a_service_area_kept_as_text_is_a_place():
    layer = layer_of([("SERVICE_AREA", "\u0627\u0633\u0645 \u0627\u0644\u0645\u0646\u0637\u0642\u0629", "String")], [("North",), ("South",)])
    assert mdgen.meaning_basis({}, "Sites", layer["fields"][0])[0] == "Name of the region" and "different things" not in (mdgen.check_box({}, layer) or "")


@pytest.mark.parametrize("alias", ["\u0631\u0642\u0645 \u0623\u0645\u0631 \u0627\u0644\u0634\u0631\u0627\u0621", "\u0631\u0642\u0645 \u0623\u0645\u0631 \u0627\u0644\u062a\u063a\u064a\u064a\u0631", "\u0631\u0642\u0645 \u0623\u0645\u0631 \u0627\u0644\u062a\u0634\u063a\u064a\u0644", "\u0631\u0642\u0645 \u0623\u0645\u0631 \u0627\u0644\u0639\u0645\u0644", "\u0631\u0642\u0645 \u0623\u0645\u0631 \u0627\u0644\u0635\u064a\u0627\u0646\u0629"])
def test_the_number_of_a_business_order_can_be_the_key(alias):
    layer = layer_of([("K1", alias, "String")], [(f"PO-{n:05}",) for n in range(200)])
    assert layer["fields"][0].get("key")


def test_a_small_table_with_a_hidden_number_does_not_say_that_it_has_no_key():
    layer = layer_of([("F1", "\u0631\u0642\u0645 \u0627\u0644\u0647\u0648\u064a\u0629", "String"), ("kind", "", "String")], [(f"10{n:08}", "a") for n in range(50)])
    assert mdgen.NO_KEY not in mdgen.layer_facts({}, layer)


@pytest.mark.parametrize("name,expected", [("work_order_no", True), ("WorkOrderNo", True), ("purchase_order_id", True), ("display_order", None), ("order_no", None), ("sort_order_id", None)])
def test_a_work_order_keeps_its_number_as_the_key(name, expected):
    layer = layer_of([(name, "", "String")], [(f"WO-{n:05}",) for n in range(200)])
    assert layer["fields"][0].get("key") is expected


@pytest.mark.parametrize("name,alias", [("PROVINCE", "\u0627\u0644\u0648\u0644\u0627\u064a\u0629"), ("REGION", "\u0627\u0644\u0645\u0642\u0627\u0637\u0639\u0629"), ("ROCK_TYPE", "\u0627\u0644\u0646\u0648\u0639 \u0627\u0644\u062c\u064a\u0648\u0644\u0648\u062c\u064a")])
def test_a_clear_name_settles_an_alias_with_two_readings(name, alias):
    layer = layer_of([(name, alias, "String")], [("North",), ("South",)])
    assert layer["fields"][0].get("values")


@pytest.mark.parametrize("name,expected", [("field_16", ""), ("RefNumberInter", ""), ("road_length", "Road length")])
def test_the_name_after_a_refused_alias_must_explain_something(name, expected):
    # A number is no name of a road.
    assert said(name, "Road name", "Integer", (1, 2)) == expected


def test_the_refused_name_still_closes_the_fields_beside_a_person():
    layer = layer_of([("student_1", "Road name", "Integer"), ("district", "", "String"), ("depth_m", "", "Double")], [(1, "North", 4.5), (2, "South", 2.5)])
    assert "North" not in repr(layer) and "4.5" not in repr(layer)


def test_a_marker_for_a_missing_value_is_no_hidden_key():
    layer = layer_of([("national_id", "", "String"), ("kind", "", "String")], [("N/A", "a"), ("1000000001", "b")])
    assert mdgen.NO_KEY in mdgen.layer_facts({}, layer)


@pytest.mark.parametrize("size", [2, 251])
def test_a_long_list_of_codes_still_explains_a_name(size):
    codes = {number: f"Road {number}" for number in range(size)}
    layer = {"name": "Sites", "geometry": "points", "count": 2, "notes": [],
             "fields": mdgen.profile([("road_name", "Road name", "Integer", codes)], iter([(0,), (1,)]))}
    mdgen.suggest_fields([layer])
    assert mdgen.meaning_basis({}, "Sites", layer["fields"][0])[0] == "Name of the road"
