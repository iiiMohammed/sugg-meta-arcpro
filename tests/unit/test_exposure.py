# SPDX-License-Identifier: Apache-2.0
import json
from datetime import date, datetime

import pytest

from metadata_author import exposure, fieldrules, mdgen, profile, standards

ANSWERS = {"title_en": "Survey", "purpose_en": "Document inspections.", "owner": "Asset office", "classification": "Restricted",
           "topic_category": "structure", "update_frequency": "Monthly"}
A = {  # Arabic labels, by what they say
    "military number": "\u0627\u0644\u0631\u0642\u0645 \u0627\u0644\u0639\u0633\u0643\u0631\u064a",
    "deputy of the president": "\u0646\u0627\u0626\u0628 \u0627\u0644\u0631\u0626\u064a\u0633",
    "who entered the report": "\u0645\u062f\u062e\u0644 \u0627\u0644\u0628\u0644\u0627\u063a",
    "home of the reporter": "\u0645\u0646\u0632\u0644 \u0627\u0644\u0645\u0628\u0644\u0651\u063a",
    "professional registration": "\u0631\u0642\u0645 \u0627\u0644\u0642\u064a\u062f \u0627\u0644\u0645\u0647\u0646\u064a",
    "signature of the geologist": "\u062a\u0648\u0642\u064a\u0639 \u0627\u0644\u062c\u064a\u0648\u0644\u0648\u062c\u064a",
    "plate of the car": "\u0644\u0648\u062d\u0629 \u0627\u0644\u0645\u0631\u0643\u0628\u0629",
    "blood group": "\u0641\u0635\u064a\u0644\u0629 \u0627\u0644\u062f\u0645",
    "storekeeper": "\u0623\u0645\u064a\u0646 \u0627\u0644\u0645\u0633\u062a\u0648\u062f\u0639",
    "date of ownership": "\u062a\u0627\u0631\u064a\u062e \u0627\u0644\u062a\u0645\u0644\u0643",
    "way to be reached": "\u0648\u0633\u064a\u0644\u0629 \u0627\u0644\u062a\u0648\u0627\u0635\u0644 \u0627\u0644\u0645\u0641\u0636\u0644\u0629",
    "signing of the contract": "\u062a\u0648\u0642\u064a\u0639 \u0627\u0644\u0639\u0642\u062f",
    "location name": "\u0627\u0633\u0645 \u0627\u0644\u0645\u0648\u0642\u0639",
}


def table(columns, rows, shown=None, name="Sites"):
    columns = [(*column, {}) if len(column) == 3 else column for column in columns]
    layer = {"name": name, "count": len(rows), "geometry": "table", "crs": "", "extent_wgs84": None, "notes": [], "filtered": False,
             "fields": mdgen.profile(columns, rows)}
    return mdgen.suggest_fields([layer], shown=shown)[0]


def one(name, kind, values, alias="", codes=None, beside=()):
    """Profile one field, with other columns of the same table beside it."""
    columns = [(name, alias, kind, codes or {}), *((other, "", "String", {}) for other in beside)]
    return table(columns, [(value, *(f"Person {i}" for _ in beside)) for i, value in enumerate(values)])["fields"][0]


def outputs(layer, answers=ANSWERS):
    """Return everything that is written about a layer."""
    document = profile.profile_doc("Survey", [layer], {}, "014", date(2026, 2, 7), answers)
    return "\n".join([
        mdgen.description(answers, [layer]), " ".join(mdgen.tags(answers, [layer])),
        mdgen.summary(answers, [layer]), mdgen.field_table(answers, layer), mdgen.check_box(answers, layer) or "",
        json.dumps(document, ensure_ascii=False, default=str), json.dumps(standards.dcat_ap(answers, document), ensure_ascii=False, default=str)])


@pytest.mark.parametrize("name, kind, values", [
    ("surface_type", "String", ["Gravel", "Asphalt", "Gravel"]), ("district_name", "String", ["Harbour", "Orchard", "Harbour"]),
    ("height_m", "Double", [3.5, 7.25, 9.0]), ("num_floors", "SmallInteger", [1, 2, 9]), ("surveyed", "Date", [datetime(2025, 1, 2), datetime(2025, 3, 4)]), ("inspection_date", "Date", [datetime(2025, 1, 2), datetime(2025, 3, 4)]),
    ("species", "String", ["Oak", "Acacia", "Oak"]), ("magnitude", "Double", [2.5, 6.1, 4.0]), ("latitude", "Double", [24.5, 24.6]),
    ("area_sqkm", "Double", [3.5, 7.25]), ("paved_yn", "SmallInteger", [0, 1]), ("has_roof", "Double", [0.0, 1.0]),
    *((name, "Date", [datetime(2025, 1, 2), datetime(2025, 3, 4)]) for name in fieldrules._DATE_INDEX),
])
def test_known_harmless_fields_show_their_values(name, kind, values):
    field = one(name, kind, values)
    assert ("range" in field or "values" in field) and "values_withheld" not in field


@pytest.mark.parametrize("name, kind, values", [
    ("remarks", "String", ["Called Dana Fox", "Closed", "Closed"]), ("fld_7", "String", ["Dana Fox", "Lee Hart", "Lee Hart"]),
    ("work_type", "String", ["Fox visit", "Hart visit"]), ("tech", "String", ["Dana Fox", "Lee Hart"]), ("ref_2", "Integer", [70412233, 70412299]), ("alias", "String", ["Fox", "Hart"]),
    ("grade", "String", ["A", "B", "B"]), ("score", "Double", [41.5, 88.0]), ("wage", "Double", [2210.5, 3120.0]),
    ("born", "Date", [datetime(1981, 1, 2), datetime(1982, 3, 4)]), ("exam_date", "Date", [datetime(2011, 1, 2), datetime(2012, 3, 4)]), ("body", "String", ["My neighbour", "The noise"]),
])
def test_a_field_that_nothing_vouches_for_shows_only_how_much_it_holds(name, kind, values):
    layer = table([(name, "", kind)], [(value,) for value in values])
    field, = layer["fields"]
    assert not {"range", "values", "longest"} & field.keys() and field["values_withheld"] is True
    assert set(field.get("stats", {})) <= {"unique"} and field["filled"] == len(values)
    text = outputs(layer)
    assert "Values not shown" in text
    assert not any(str(value)[:10] in text for value in values if len(str(value)) > 1)


def test_a_hidden_person_takes_the_values_of_the_whole_table_along():
    kinds = ["Extension", "Garage", "Garage"]
    assert "values" in one("surface_type", "String", kinds)
    for person in ("owner_name", "fname", "OWNERNME1", "MAIL_NAME", "grantor", "taxpayers", "signature", "reported_by", "donor_name", "vorname",
                   "contractor_name", "owner_of_record", "enumerator", "next_of_kin", "inspected_by", "phone", "email", "project_owner", "business_owner_name", "office_manager",
                   "Office_Buildings.tenant_name", "reporter_name", "insp_by", "complainant_name", "officer_name"):
        assert one("surface_type", "String", kinds, beside=[person])["values_withheld"], person
    # Codes that the source declares and answers to a yes or no question stay.
    assert [c["label"] for c in one("surface_type", "SmallInteger", [1, 2, 2], codes={1: "Extension", 2: "Garage"}, beside=["owner_name"])["codes"]] == [
        "Extension", "Garage"]
    assert "values" in one("has_garage", "String", ["Yes", "No", "No"], beside=["owner_name"])
    # The user who edits the records, an address and the telephone of an office name nobody that the table is about.
    for other in ("created_by", "last_edited_user", "Editor", "dataOwner", "EditorName", "Sites.created_by", "road_name", "office_address", "business_phone_number", "website_address"):
        assert "values" in one("surface_type", "String", kinds, beside=[other]), other


def test_a_value_outside_the_declared_codes_is_not_shown():
    for name in ("status", "district", "fld_7"):
        layer = table([(name, "", "String", {"A": "Open", "B": "Closed"})], [("A",), ("B",), ("Dana Fox",)])
        assert [c["label"] for c in layer["fields"][0]["codes"]] == ["Open", "Closed"]
        assert "Dana Fox" not in outputs(layer)


def test_the_words_yes_and_no_must_be_the_only_values():
    assert "values" in one("checked", "String", ["Y", "N", "N"])
    assert "values" not in one("checked", "String", ["Y", "N", "Dana Fox"])


def close_to(name, alias, meaning):
    """Return a field after the author typed a meaning for it."""
    layer = {"name": "Sites", "fields": mdgen.profile([(name, alias, "String", {})], [("Dana Fox",), ("Lee Hart",)])}
    return mdgen.suggest_fields([layer], answers={"fields": {f"Sites/{name}": {"meaning_en": meaning}}})[0]["fields"][0]


@pytest.mark.parametrize("name, alias, meaning", [
    *(("condition", "", text) for text in ("Who reported the tree", "Names of volunteers", "Mayor", "Free remarks about the visitor", "Status (finder)")),
    *(("fld_7", text, "") for text in ("District (name of the finder)", "Who set the status", "Finder's district", "Condition assigned by the mayor",
                                       "Notes on status", "Name of the mayor of the city", "Visa status", "Heart condition")),
    *((text, "Status", "") for text in ("found_by", "mayor", "remarks", "crew_lead", "persons", "nickname")),
    ("fld_7", "Seen by", "Status"),
    *((text, "", "") for text in ("status_by", "condition_by", "species_observed_by", "district_official", "district_boss", "source", "status_update", "condition_observations", "condition_report",
                                  "city_and_name")),
    ("status", "\u0627\u0644\u0627\u0633\u0645", ""), ("status", "Name", ""), ("material_other", "", ""),
    *((text, "Status", "") for text in ("whose", "\u0627\u0644\u0645\u062a\u0635\u0644")),
])
def test_every_word_of_the_name_the_alias_and_the_meaning_must_be_known(name, alias, meaning):
    assert not {"values", "longest"} & close_to(name, alias, meaning).keys()


def test_a_long_code_list_does_not_let_other_values_through():
    layer = table([("species", "", "String", {str(i): f"Tree {i}" for i in range(300)})], [("1",), ("2",), ("Planted by Dana Fox",)])
    assert "Dana Fox" not in outputs(layer)


def test_a_field_hidden_by_its_meaning_or_its_values_closes_the_layer():
    columns = [("site", "", "String", {}), ("surface_type", "", "String", {})]
    for values, meaning in ((("K1", "K2"), "Name of the site owner"), (("dana.fox@example.invalid", "lee.hart@example.invalid"), "")):
        layer = {"name": "Sites", "fields": mdgen.profile(columns, [(values[0], "Clay"), (values[1], "Sand")])}
        shared = {"site": {"meaning": meaning, "unit": "", "basis": "shared defaults"}} if meaning else None
        fields = mdgen.suggest_fields([layer], shared)[0]["fields"]
        assert fields[0]["personal"] and "values" not in fields[1]


def test_a_meaning_for_another_map_does_not_open_a_field():
    layer = {"name": "Sites", "fields": mdgen.profile([("fld_7", "", "String", {})], [("Dana Fox",), ("Lee Hart",)])}
    shared = {"fld_7": {"meaning": "Type of the road", "unit": "", "basis": "other map"}}
    assert "values" not in mdgen.suggest_fields([layer], shared)[0]["fields"][0]


@pytest.mark.parametrize("definition, shown", [
    ("Name of the finder, see https://example.invalid/help", False), ("Remarques du declarant", False), ("Condition", True), ("", True),
    ("Enter any remarks about the visitor", False), ("M = married, D = divorced", False), ("Free text", False), ("Enter the name", False), ("Same as admission of the patient", False),
    ("Enter the condition of the building", True), ("0 = no, 1 = yes", True), ("n/a", True), ("Text field", True), ("Not available", True)])
def test_a_definition_that_cannot_be_read_closes_the_field(definition, shown):
    fields = mdgen.profile([("condition", "", "String", {})], [("Dana Fox",), ("Lee Hart",)])
    fields[0]["_definition"] = definition, definition
    assert ("values" in mdgen.suggest_fields([{"name": "Sites", "fields": fields}])[0]["fields"][0]) is shown


@pytest.mark.parametrize("name, alias, meaning, open_", [
    ("COMPANY", "Owner name", "", False), ("COMPANY", "", "Name of the owner", False), ("BUSINESS_PHONE", "Owner mobile", "", False),
    ("COMPANY", "Company name", "", True), ("OFFICE_PHONE", "Office phone", "", True), ("created_by", "Created By", "", True), ("last_edite", "", "", True), ("created_us", "", "", True), ("Editor", "", "", True),
    ("FEATUREOWNER", "Owner name", "", False), ("feature_owner_phone", "", "", False), ("FEATUREOWNER", "Owning agency for the feature", "", True), ("dataOwner", "", "", True)])
def test_an_office_that_holds_a_person_closes_the_layer(name, alias, meaning, open_):
    layer = {"name": "Shops", "fields": mdgen.profile([(name, alias, "String", {}), ("surface_type", "", "String", {})], [("Dana Fox", "Clay"), ("Lee Hart", "Sand")])}
    answers = {"fields": {f"Shops/{name}": {"meaning_en": meaning}}}
    assert ("values" in mdgen.suggest_fields([layer], answers=answers)[0]["fields"][1]) is open_


def test_the_end_of_a_long_definition_counts():
    text = "Condition of the building. " + "The condition is recorded in the survey of the area. " * 5 + "The clerk adds what the neighbours say."
    fields = mdgen.profile([("condition", "", "String", {})], [("Dana Fox",), ("Lee Hart",)])
    fields[0]["_definition"] = text, text
    assert "values" not in mdgen.suggest_fields([{"name": "Sites", "fields": fields}])[0]["fields"][0]


@pytest.mark.parametrize("alias", ["Location in the district", "Road in the village", "Directions to the house", "Directions", "Conditions of the permit", "Status data",
                                   "Name / Village", "Street, city", "House - Street - District", "Name or city", "Name in the village", "Street city",
                                   "\u0627\u0644\u0645\u0648\u0642\u0639 \u0641\u064a \u0627\u0644\u062d\u064a", "\u0645\u0648\u0642\u0639 \u0627\u0644\u062d\u0627\u0644\u0629",
                                   "\u0627\u0644\u0634\u0631\u0648\u0637"])
def test_a_text_is_shown_only_when_its_first_part_is_a_kind_or_a_place(alias):
    assert "values" not in one("fld_7", "String", ["Behind the house of Dana Fox", "Ask Lee Hart"], alias=alias)


@pytest.mark.parametrize("table_name, open_", [("Employees", False), ("db.sde.Tenants", False), ("Parcels", True)])
def test_a_joined_table_of_people_closes_the_layer(table_name, open_):
    rows = [("Lab", "Widowed"), ("Gym", "Married")]
    joined = table([("Schools.NAME", "Name", "String"), (f"{table_name}.STATUS", "Status", "String")], rows)
    assert ("values" in joined["fields"][1]) is open_ and not joined["fields"][0]["personal"]
    assert ("values" in table([("NAME", "", "String"), ("STATUS", "Status", "String")], rows, name=table_name.rpartition(".")[2])["fields"][1]) is open_


@pytest.mark.parametrize("name, closed", [
    ("employees.csv", True), ("Employees 31.12.2025", True), ("Patients of Dr. Fox", True), ("Copy of Employees", True),
    ("\u0627\u0644\u0645\u0648\u0638\u0641\u064a\u0646 31.12.2025", True), ("hr.Employees_Copy", True), ("Farmers", True), ("\u0627\u0644\u0645\u0648\u0638\u0641\u0648\u0646", True), ("\u0627\u0644\u0645\u0631\u0636\u0649", True),
    ("Roads.shp", False), ("parcels_by_owner", False), ("\u0627\u0644\u0637\u0631\u0642", False)])
def test_a_layer_named_for_people_is_closed(name, closed):
    assert ("values" not in table([("fld_1", "Status", "String")], [("Sick",), ("Well",)], name=name)["fields"][0]) is closed


def test_the_expiry_of_a_card_and_the_number_of_a_flat_stay_out():
    assert "range" not in one("id_expiry", "Date", [datetime(2024, 1, 1), datetime(2025, 1, 1)])
    assert "range" in one("permit_expiry", "Date", [datetime(2024, 1, 1), datetime(2025, 1, 1)])
    assert "range" not in one("UNIT_NUM", "Integer", [3, 204, 9], alias="Unit No")


@pytest.mark.parametrize("name, alias, shown", [("permit_no", "Number of permit", False), ("num_house", "", False), ("num_floors", "", True), ("fld_1", "Number of floors", True)])
def test_a_number_of_one_thing_is_no_count(name, alias, shown):
    assert ("range" in one(name, "Integer", [3, 12, 45, 71], alias=alias)) is shown


def test_a_long_text_says_that_its_values_are_not_shown():
    for values in ([f"note {k}" for k in range(60)], ["word " * 60, "text " * 60]):
        assert "Values not shown" in mdgen._value_lines(one("remarks", "String", values))


def test_an_age_stays_out_beside_a_plain_alias():
    assert "range" not in one("AGE", "Integer", [34, 87], alias="Years")


def test_a_unit_with_a_raised_digit_keeps_the_range():
    assert "range" in one("area_m2", "Double", [10.5, 20.5], alias="Area (m\u00b2)")


def test_a_row_number_with_an_alias_that_says_something_else_stays_out():
    assert "range" in one("FID_1", "Integer", [7, 8, 9])
    assert "range" not in one("FID_1", "Integer", [7041223, 7041299], alias="\u0631\u0642\u0645 \u0627\u0644\u0645\u0644\u0641")


def test_a_label_of_the_author_or_an_alias_can_close_the_layer():
    columns = [("fld_7", "", "String", {}), ("surface_type", "", "String", {})]
    rows = [("Dana Fox", "Clay"), ("Lee Hart", "Sand")]
    typed = {"fields": {"Sites/fld_7": {"meaning_en": "Name of the reporter"}}}
    shared = {"fld_7": {"meaning": "Name of the volunteer", "unit": "", "basis": "shared defaults"}}
    for alias, answers, defaults in (("Fixed by", None, None), ("", typed, None), ("", None, shared), ("Nationality", None, None)):
        columns[0] = ("fld_7", alias, "String", {})
        layer = {"name": "Sites", "fields": mdgen.profile(columns, rows)}
        assert "values" not in mdgen.suggest_fields([layer], defaults, answers=answers)[0]["fields"][1]


def test_no_revision_is_stated_when_a_later_one_is_not_shown():
    known = table([("last_updated", "", "Date")], [(datetime(2020, 1, 1),), (datetime(2021, 1, 1),)])
    hidden = table([("last_updated", "", "Date"), ("owner_name", "", "String")], [(datetime(2020, 1, 1), "Dana Fox"), (datetime(2025, 1, 1), "Lee Hart")])
    assert mdgen.date_roles([known]) and not mdgen.date_roles([known, hidden])


def test_an_arabic_word_with_two_meanings_does_not_open_a_field():
    alias = "\u062d\u0627\u0644\u0629 \u0627\u0644\u062d\u0645\u0644"  # Condition of the pregnancy, or of the load
    assert "values" not in one("status", "String", ["Twins", "Miscarried"], alias=alias)


def test_no_period_is_stated_when_some_dates_are_not_shown():
    known = table([("survey_date", "", "Date")], [(datetime(2020, 1, 1),), (datetime(2021, 1, 1),)])
    hidden = table([("survey_date", "", "Date"), ("owner_name", "", "String")], [(datetime(1990, 1, 1), "Dana Fox"), (datetime(2025, 1, 1), "Lee Hart")])
    assert mdgen.time_span([known]) and mdgen.time_span([known, hidden]) is None


def test_a_date_with_codes_leaves_the_period_and_the_revision_unknown():
    layer = table([("survey_date", "", "Date"), ("last_updated", "", "Date", {datetime(2025, 5, 1): "Second round"}), ("inspection_date", "", "Date", {datetime(2025, 5, 1): "Second round"})],
                  [(datetime(2020, 1, 1), datetime(2025, 5, 1), datetime(2025, 5, 1)), (datetime(2021, 1, 1), datetime(2025, 5, 1), datetime(2025, 5, 1))])
    assert mdgen.time_span([layer]) is None and "revision" not in mdgen.date_roles([layer])


@pytest.mark.parametrize("name", ["region_dir", "RegionDir", "REGIONADMIN", "district_admn", "coord_region", "zone_sign", "gov_region",
                                  "PROV_NAME", "prov_type", "cntr_nm"])
def test_a_short_form_that_can_be_a_person_keeps_a_text_closed(name):
    assert "values" not in one(name, "String", ["Dana Fox", "Lee Hart"])
    assert "values" not in one(name, "String", ["Dana Fox", "Lee Hart"], alias=name.replace("_", " ").title())


@pytest.mark.parametrize("name, alias", [("DISTRICTNAME", ""), ("region_nm", ""), ("prov_nm", "Province name")])
def test_a_place_that_is_spelled_out_shows_its_names(name, alias):
    assert "values" in one(name, "String", ["North", "South"], alias=alias)


def test_a_definition_shared_by_many_fields_can_still_name_a_person():
    fields = mdgen.profile([("condition", "", "String", {})], [("Dana Fox",), ("Lee Hart",)])
    fields[0]["_definition"] = "", "Nom du declarant. Personne qui signale"
    assert "values" not in mdgen.suggest_fields([{"name": "Sites", "count": 2, "fields": fields}])[0]["fields"][0]


def test_a_meaning_of_the_author_can_open_a_field():
    assert "values" in close_to("fld_7", "", "Type of the road")


@pytest.mark.parametrize("name, alias", [("body_weight_kg", ""), ("number_of_wives", ""), ("fee_usd", ""), ("home_distance_km", ""),
                                         ("body_temperature", ""), ("created", "Date of hiring"), ("updated", "Day he died")])
def test_numbers_and_dates_about_a_person_stay_out(name, alias):
    kind, values = ("Date", [datetime(1987, 3, 14), datetime(1991, 3, 14)]) if alias else ("Double", [71.5, 88.25])
    assert "range" not in one(name, kind, values, alias=alias)


def test_a_stored_area_that_was_hidden_is_not_quoted():
    layer = table([("owner_name", "", "String"), ("area_km2", "", "Double")], [("Dana Fox", 7.3125), ("Lee Hart", 1.5)])
    layer.update(geometry="polygons", count=2, sizes=[{"field": "area_km2", "checked": 2, "different": 1, "stored": [7.3125, 7.3125], "drawn": [1.0, 1.0]}])
    text = mdgen.check_box(ANSWERS, layer)
    assert "area_km2 differs by more than 5%" in text and "7.31" not in text and "map shows" not in text


@pytest.mark.parametrize("alias", ["Dana's list", "Name of the visitor", A["who entered the report"], A["way to be reached"]])
def test_a_label_that_says_something_else_closes_the_field(alias):
    assert "values" in one("surface_type", "String", ["Gravel", "Sand", "Sand"])
    assert "values" not in one("surface_type", "String", ["Gravel", "Sand", "Sand"], alias=alias)


def test_a_tick_shows_one_field_until_its_type_or_alias_changes():
    columns, rows = [("fld_7", "Batch", "String")], [("K-17",), ("K-18",), ("K-18",)]
    closed = table(columns, rows)
    ticket = exposure.ticket(closed["fields"][0])
    opened = table(columns, rows, {"Sites": {"fld_7": ticket}})
    assert "values" in opened["fields"][0] and "K-18" in outputs(opened) and "K-18" not in outputs(closed)
    for shown in ({"Other": {"fld_7": ticket}}, {"Sites": {"fld_8": ticket}}, {"Sites": {"fld_7": "0" * 16}}):
        assert "values" not in table(columns, rows, shown)["fields"][0]
    assert "values" not in table([("fld_7", "Reporter", "String")], rows, {"Sites": {"fld_7": ticket}})["fields"][0]
    assert "values" not in table([("fld_7", "Batch", "Integer")], [(17,), (18,), (18,)], {"Sites": {"fld_7": ticket}})["fields"][0]


def test_a_tick_never_opens_a_personal_field():
    field = {"name": "fld_7", "alias": "fld_7", "type": "String"}
    rows = [("dana.fox@example.invalid",), ("lee.hart@example.invalid",)]
    layer = table([("fld_7", "", "String")], rows, {"Sites": {"fld_7": exposure.ticket(field)}})
    assert layer["fields"][0]["personal"] and "example.invalid" not in outputs(layer)


def test_keys_links_and_meanings_use_the_values_before_they_go():
    sites = {"name": "Sites", "fields": mdgen.profile([("site_id", "", "String", {})], [(f"K-{i}",) for i in range(40)]), "count": 40}
    visits = {"name": "Visits", "fields": mdgen.profile([("visit_id", "", "String", {}), ("site_id", "", "String", {})],
                                                        [(f"V-{i}", f"K-{i % 7}") for i in range(80)]), "count": 80}
    for layer in (sites, visits):
        layer.update(geometry="table", crs="", extent_wgs84=None, notes=[], filtered=False)
    mdgen.suggest_fields([sites, visits])
    assert sites["fields"][0]["key"] and visits["fields"][1].get("values") is None
    assert "Refers to site_id in Sites" in mdgen.field_table(ANSWERS, visits)


@pytest.mark.parametrize("name, alias, personal", [
    *(("fld_1", A[key], True) for key in ("military number", "deputy of the president", "who entered the report", "home of the reporter",
                                          "professional registration", "signature of the geologist", "plate of the car", "blood group", "storekeeper")),
    ("fld_1", "\u0627\u0644\u0627\u0633\u0645 \u0628\u0627\u0644\u0643\u0627\u0645\u0644", True),
    ("geo_nm", "\u0627\u0644\u0627\u0633\u0645 \u0627\u0644\u062c\u064a\u0648\u0644\u0648\u062c\u064a", False),
    ("tech", "\u0627\u0633\u0645 \u0627\u0644\u062c\u064a\u0648\u0644\u0648\u062c\u064a", True),
    ("fld_1", "\u062a\u0648\u0642\u064a\u0639 \u0627\u0644\u0645\u0630\u0643\u0631\u0629", False), ("fld_1", "\u0648\u0635\u0641 \u0627\u0644\u0645\u0628\u0644\u063a", False),
    ("fld_1", A["signing of the contract"], False), ("fld_1", A["location name"], False),
    *((name, "", True) for name in ("military_no", "logged_by", "examined_by", "iss_by", "auth_by", "signature", "inspector_signature", "blood_group", "blood_type",
                                    "geologist_name", "storekeeper", "witness_name", "next_of_kin", "approver")),
    *((name, "", False) for name in ("spectral_signature", "signature_date", "geologic_unit", "guide", "blood_bank", "approval_status", "badge_color")),
])
def test_more_labels_that_only_a_person_has(name, alias, personal):
    assert mdgen.personal_name(name, alias) is personal


# Invented fields that hold something about a person: the name and an alias. None of the names tells it to a rule.
ROLES = ("reporter", "finder", "neighbour", "witness", "crew lead", "sampler", "diver", "pilot", "warden", "steward", "keeper", "curator", "liaison")
FACTS = ("handle", "remark", "badge", "home", "habit", "quote", "pension", "leave", "score", "illness", "call time", "family", "vehicle")
MARKED = [(f"fld_{number}", f"{role} {fact}") for number, (role, fact) in enumerate((r, f) for r in ROLES for f in FACTS)]


@pytest.mark.parametrize("aliased", [True, False])
@pytest.mark.parametrize("kind", ["String", "Integer", "Date"])
def test_no_marker_of_an_invented_person_reaches_any_output(aliased, kind):
    assert len(MARKED) >= 150
    columns = [(name, alias if aliased else "", kind) for name, alias in MARKED]

    def value(column, row):
        if kind == "String":
            return f"ZQ{column}x{row % 3}"
        return 7_700_000 + column * 10 + row % 3 if kind == "Integer" else datetime(1931 + row % 3, 1 + column % 12, 5)

    rows = [[value(column, row) for column in range(len(MARKED))] for row in range(6)]
    text = outputs(table(columns, rows))
    values = {cell for row in rows for cell in row}
    written = {str(cell)[:10] for cell in values} | ({f"{cell:,}" for cell in values} if kind == "Integer" else set())
    assert not [cell for cell in written if cell in text]
