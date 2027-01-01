# SPDX-License-Identifier: Apache-2.0
"""Synthetic field inventories, text safety and dictionary rendering."""
import datetime as dt
import re
import xml.etree.ElementTree as ElementTree
from decimal import Decimal
from html.parser import HTMLParser

import pytest

from metadata_author import mdgen

ANSWERS = {"title_en": "Tree survey", "owner": "Parks", "topic_category": "environment", "classification": "Public",
               "purpose_en": "Count mature trees.", "update_frequency": "Annually", "licence": "Reuse allowed",
               "keywords_en": ["canopy", "trees", "Canopy"], "area_en": "Park"}


def layer(rows, fields, name="Tree records"):
    return {"fields": mdgen.profile(fields, iter(rows)), "count": len(rows), "name": name, "geometry": "points",
                "filtered": True, "joined": True, "empty_shapes": 0, "notes": [], "filter": "never include this expression"}


def column(*entries, kind="String", title="kind", alias=None, labels=None):
    return mdgen.profile([(title, alias or title, kind, labels)], ((v,) for v in entries))[0]


def test_unicode_frequency_roundtrip_and_domain_labels():
    token = "\u0634\u062c\u0631"
    result = column(token, None, "", token, "Ash")
    assert (result["filled"], result["rows"]) == (3, 5)
    assert result["values"] == [[token, 2], ["Ash", 1]]
    assert column(4, 3, 3, kind="Integer", labels={3: "Rain", 4: "Snow"})["values"][0] == ["Rain", 2]


@pytest.mark.parametrize("value", [float("inf"), float("-inf"), float("nan"), Decimal("NaN"), Decimal("Infinity")])
def test_bad_measurements_do_not_change_extrema(value):
    field = column(4, value, 9, kind="Double")
    assert field["range"] == [4, 9] and field["filled"] == 2
    assert field["distinct"] == 2 and "values" not in field


def test_repeated_numbers_and_text_limits():
    assert column(9, 2, 2, 12, 12, kind="Integer")["values"] == [[2, 2], [12, 2], [9, 1]]
    assert "values" not in column("t" * 101)
    assert column(*map(str, range(25)))["distinct"] == 25
    assert column(*map(str, range(26)))["distinct"] is None


@pytest.mark.parametrize("label", [
    "nid", "person_name", "ownerID", "DOB", "address", "secret", "tel", "user", "customer_name",
    "last_edited_user", "device.password", "account_number", "passport", "first_name", "addr",
    "\u0627\u0633\u0645_\u0627\u0644\u0645\u0627\u0644\u0643",
    "\u0631\u064e\u0642\u0645-\u0627\u0644\u062d\u0650\u0633\u0627\u0628",
    "\u0627\u0644\u0647\u0648\u064a\u0629", "\u062c\u0648\u0627\u0632", "\u0628\u0631\u064a\u062f",
])
def test_sensitive_labels_work_for_columns_and_aliases(label):
    for item in [column("redact", title=label), column("redact", alias=label)]:
        assert item["personal"] and "redact" not in repr(item)


@pytest.mark.parametrize("value", [
    Decimal(10**9), float(2 * 10**9), 5 * 10**8, "SA " + ("3" * 22),
    "S A " + ("3" * 22), "Contact sample@example.invalid", "\u0661" * 10,
])
def test_sensitive_values_remain_hidden(value):
    result = column(value, kind="String" if isinstance(value, str) else "Double")
    assert result["personal"] and result["filled"] == 1
    assert not {"range", "stats", "longest", "values", "distinct"}.intersection(result)


def test_public_labels_and_numeric_measures():
    for name in ("street_name", "hotel_class", "report_date", "species"):
        assert not mdgen.personal_name(name)
    assert column(65.2, 4.25, kind="Double")["range"] == [4.25, 65.2]


def test_dates_ordered_and_distinct_from_update_events():
    start = dt.datetime(2025, 6, 7, 8, 9)
    records = layer([(start, dt.date(2025, 6, 8), dt.date(2026, 1, 1))],
                    [("observation_date", "", "Date", None), ("inspection_date", "", "DateOnly", None),
                     ("modified", "", "DateOnly", None)])
    mdgen.suggest_fields([records])
    assert mdgen.time_span([records]) == (start, dt.datetime(2025, 6, 8))
    assert mdgen.date_roles([records]) == {"revision": "2026-01-01"}
    assert "2025-06-07" in mdgen.summary(ANSWERS, [records])


def test_author_and_alias_meanings_and_units():
    fields = [("height_m", "Tree height", "Double", None), ("label", "label", "String", None)]
    data = mdgen.suggest_fields([layer([(8, "Healthy")], fields)])
    answers = dict(ANSWERS, fields={"Tree records/height_m": {"meaning_en": "Measured height"}})
    description = mdgen.description(answers, data)
    assert "<b>Measured height</b><br/>\nheight_m</td>" in description and ">8 m</td>" in description
    assert mdgen.repeated_names(answers, data) == ["Tree records/label"] and not mdgen.missing_meanings(answers, data)
    assert mdgen.alias_meaning("column", "\u03ba") == ""
    assert mdgen.alias_meaning("Area", "AREA") == ""


def test_safe_html_stable_order_and_tags():
    schema = [("species", "Tree species", "String", None), ("mobile", "mobile", "String", None)]
    rows = [("<em>A</em>", "opaque"), ("Oak", "opaque")]
    item = layer(rows, schema)
    answers = dict(ANSWERS, title_ar="\u0627", keywords_ar=["\u0627"])
    html = mdgen.description(answers, [item])
    assert html == mdgen.description(answers, [layer(rows[::-1], schema)])
    for term in ("opaque", "<em>", "never include", "\u0627"):
        assert term not in html
    for term in ("&lt;em&gt;", "Tree species", "(filtered)", "(joined)", "Personal values are not shown for Tree records (filtered) (joined): mobile"):
        assert term in html
    assert mdgen.tags(answers, [item]) == ["canopy", "trees", "Park", "environment", "Tree records"]
    assert mdgen.layer_text(answers, item)["title"] == item["name"]


def test_rendering_limits_include_markup():
    item = layer([("Oak",)], [("tree", "Species", "String", None)])
    item["fields"] *= 2000
    long_text = dict(ANSWERS, purpose_en="canopy " * 200)
    assert len(mdgen.description(long_text, [item]).encode()) <= 60000
    assert len(mdgen.summary(long_text, [item])) <= 501
    assert len(mdgen.layer_text(long_text, item)["description"].encode()) <= 60000


def test_summary_statistics_are_labeled():
    field = column(*range(42), kind="Double")
    field["stats"] = {"unique": 42, "median": 20.5, "outliers": 1}
    assert mdgen._value_lines(field, unit="m") == ["0 to 41 m", "Median 20.5"]


@pytest.mark.parametrize("name,kind,values,lines", [
    ("built_year", "Integer", [1948, 2001, 1990, 1990] * 3 + list(range(1950, 1980)), ["1948 to 2001"]),
    ("visits_per_year", "Integer", [900, 15000] + list(range(1000, 1030)), ["900 to 15,000", "Median 7"]),
    ("zip", "Integer", [12345, 12346, 12346], ["12346 (2)", "12345 (1)"]),
    ("seen", "Date", [dt.datetime(2026, 1, 2), dt.datetime(2026, 3, 4)], ["2026-01-02 to 2026-03-04"]),
    ("seen", "Date", [dt.datetime(2026, 1, 2, 8, 30), dt.datetime(2026, 3, 4)], ["2026-01-02 08:30 to 2026-03-04 00:00"]),
    ("size", "Double", [3.6550000000000002, *range(4, 12)], ["3.655 to 11", "Median 7"]),
    ("size", "Single", [3.200000047683716, *range(4, 12)], ["3.2 to 11", "Median 7"]),
    ("stage", "SmallInteger", [1, 1, 2], ["1 (2)", "2 (1)"]),
    ("note", "String", [None, "a", "b", "a"], ["a (2)", "b (1)", "Empty in 1 record"]),
])
def test_values_read_as_a_person_would_write_them(name, kind, values, lines):
    field = column(*values, kind=kind, title=name)
    field["stats"] = {"median": 7, "outliers": 2}
    assert mdgen._value_lines(field) == lines


def test_the_source_of_the_meanings_is_said_once():
    item = {"name": "Pipes", "geometry": "table", "count": 1, "links": [], "fields": mdgen.profile(
        [(name, name, "String", None) for name in ("pipe_id", "pipe_type", "zzq")], [("a", "b", "c")])}
    mdgen.suggest_fields([item])
    text = mdgen.field_table({"fields": {"Pipes/zzq": {"meaning_en": "Test mark"}}}, item)
    assert text.endswith("<p>The meaning of zzq was written by the author. "
                         "The other meanings were suggested from the field names.</p>\n")
    assert "name rule" not in text


def test_the_terms_of_use_stay_when_details_are_omitted():
    item = layer([("Oak",)], [("tree", "Species", "String", None)])
    item["fields"] *= 2000
    text = mdgen.description(ANSWERS, [item])
    assert "Some details were omitted" in text and "<b>AI use</b>" in text


def test_embedded_private_values_are_hidden_including_domain_labels():
    for text in ("Call 055-123-4567.", "ID: " + "1" * 10, "Details " * 8 + "SA" + "0" * 22,
                 "account: " + "test@example.invalid", "as recorded: +966 55 123 4567"):
        for spec, code in [(("note", "Note", "String", None), text),
                           (("kind", "Type", "Integer", {1: text}), 1)]:
            f, = mdgen.profile([spec], [(code,)])
            assert f["personal"] and text not in repr(f)


def test_number_boundaries_and_short_credentials_hide_even_earlier_values():
    grouped = "\u0661" + ("\u066c" + "\u0661" * 3) * 3
    for value in ("ID " + "1" * 10 + " 42", "7 1,111,111,111 42", grouped,
                  "7 +966 55\u2011123\u20114567 42", "SA " + "0" * 22 + " 42", "Bearer x"):
        f, = mdgen.profile([("ref", "Ref", "String", None)], [("previous",), (value,)])
        assert f["personal"] and f["filled"] == 2 and "values" not in f
        assert value not in repr(f) and "previous" not in repr(f)
    assert not mdgen.looks_personal("1" * 11)


def test_tracking_identifiers_and_credentials_do_not_expose_values():
    for key in ("created_user", "last_edited_user", "Editor", "source.Creator", "employee_id", "patient_name",
                "username", "password", "api_key", "owner_id", "access_token"):
        f, = mdgen.profile([(key, key, "String", None)], [("Private test marker",)])
        assert f["personal"] and "values" not in f


def test_sensitive_alias_and_inherited_meaning_do_not_reach_outputs():
    marker = "test@example.invalid"
    lyr = layer([("private",)], [("ref", marker, "String", None)])
    mdgen.suggest_fields([lyr], {"ref": {"meaning": marker}})
    assert lyr["fields"][0]["personal"]
    assert marker not in repr([lyr, mdgen.description(ANSWERS, [lyr])])
    assert not mdgen.alias_meaning("kind", marker)


def test_large_stream_late_private_value_suppresses_earlier_values():
    rows = ((str(i), "ordinary" if i < 99999 else "test@example.invalid") for i in range(100000))
    code, note = mdgen.profile([("code", "", "String", None), ("note", "", "String", None)], rows)
    assert code["filled"] == 100000 and code["distinct"] is None
    assert note["personal"] and "values" not in note and note["filled"] == 100000


def test_credentials_embedded_in_notes_are_sensitive():
    for value in ('{"token":"marker"}', '?client_secret=marker', '?refresh_token=marker', '?key=marker'):
        assert mdgen.looks_personal(value) and mdgen.CREDENTIAL.search(value)


@pytest.mark.parametrize("name", ["otherPhone", "ALTERNATEMOBILE", "personalAddress", "callerDOB", "ownerLogin"])
def test_compound_personal_labels_suppress_unstructured_examples(name):
    for item in (column("opaque", title=name), column("opaque", alias=name)):
        assert item["personal"] and item["filled"] == 1
        assert "opaque" not in repr(item)


@pytest.mark.parametrize("value", [
    100_000_000, 500_000_000, 1_000_000_000, 966_100_000_000, 966_500_000_000,
    199_999_999.0, Decimal("599999999"), 2_999_999_999, 966_199_999_999, 966_599_999_999,
])
def test_final_sensitive_measurement_discards_extrema_after_histogram_overflow(value):
    result = column(*range(30), value, kind="Double")
    assert result["personal"] and result["rows"] == result["filled"] == 31
    assert {"stats", "values", "distinct", "range", "longest"}.isdisjoint(result)


@pytest.mark.parametrize("value", [99_999_999, 100_000_000.5, 200_000_000, 600_000_000, 3_000_000_000,
                                   966_200_000_000, 966_600_000_000, Decimal("500000000.25")])
def test_nearby_public_measurements_keep_exact_ranges(value):
    result = column(*range(30), value, kind="Double")
    assert not result["personal"] and result["range"] == [0, value] and result["distinct"] is None


@pytest.mark.parametrize("marker", ["key=x", "sig:", "basic x", "a@b.co", "x" * 150 + " 050-123-4567"])
def test_short_and_long_private_text_after_histogram_overflow(marker):
    result = column(*(str(i) for i in range(40)), None, " ", marker)
    assert result["personal"] and result["filled"] == 41 and result["rows"] == 43
    assert "values" not in result and "longest" not in result


@pytest.mark.parametrize("label", [
    "surname", "fname", "last_nm", "middle_name", "inspector", "InspectorName", "INSPECTORNAME", "project_manager",
    "tenant_en", "client_name", "cust_name", "emp_no", "approved_by", "surveyedBy", "assigned_to", "id_no",
    "national_no", "civil_id", "tax_id", "plate_no", "vehicle_plate", "driver_licence", "rightsHolder", "mob", "whatsapp",
    "\u0627\u0633\u0645 \u0627\u0644\u0645\u0633\u062a\u0623\u062c\u0631",  # tenant name
    "\u0627\u0644\u0645\u0647\u0646\u062f\u0633",  # engineer
    "\u0627\u0633\u0645 \u0627\u0644\u0639\u0627\u0626\u0644\u0629",  # family name
    "\u0631\u0642\u0645 \u0627\u0644\u0644\u0648\u062d\u0629",  # plate number
])
def test_people_and_their_numbers_are_hidden_by_label(label):
    for item in (column("opaque", title=label), column("opaque", alias=label)):
        assert item["personal"] and item["filled"] == 1 and "opaque" not in repr(item)


@pytest.mark.parametrize("label", [
    "name", "road_name", "park_name_en", "parent_id", "grid_no", "reagent_name", "client_type", "person_count",
    "residents", "trees_per_inspector", "plate_thickness", "managed_by", "land_use", "stakeholder", "Tree height",
    "\u0627\u0633\u0645 \u0627\u0644\u0634\u0627\u0631\u0639",  # street name
    "\u0639\u062f\u062f \u0627\u0644\u0645\u0647\u0646\u062f\u0633\u064a\u0646",  # number of engineers
])
def test_places_counts_and_categories_stay_visible(label):
    assert not mdgen.personal_name(label)
    assert column("Oak", "Oak", title=label)["values"] == [["Oak", 2]]


def test_rule_meanings_do_not_hide_public_fields():
    for name in ("adm1_name", "adm1_pcode", "adm2_en", "valid_on", "area_sqkm", "center_lat"):
        proposal = mdgen.suggestion(name, name, "String", True)
        assert not proposal or not mdgen.personal_name(proposal["meaning"]), proposal


@pytest.mark.parametrize("text", [
    "+44 20 7946 0958", "Call +1 (202) 555-0147 today", "+33.1.23.45.67.89", "00971 50 123 4567",
    "GB82 WEST 1234 5698 7654 32", "Pay AE070331234567890123456 monthly", "gb82west12345698765432",
    "Contact: Sample Person", "Inspector name = Sample", "Checked with Mr. Sample",
])
def test_foreign_numbers_and_labelled_people_in_text_are_hidden(text):
    for item in (column("Oak", text), column(1, kind="Integer", labels={1: text})):
        assert item["personal"] and "values" not in item and text not in repr(item)


@pytest.mark.parametrize("text", [
    "+24.713612 +46.675300", "+24.7136 46.6753", "2026-01-01T10:00:00+03:00", "GB82 WEST 1234 5698 7654 33",
    "001234567890", "AB12 CDEF 3456 GHIJ", "Contact pending", "Type: Oak", "MS 39",
])
def test_coordinates_codes_and_plain_notes_stay_visible(text):
    item = column(text)
    assert not item["personal"] and item["values"] == [[text, 1]]


def test_team_owner_in_a_form_answer_is_not_a_private_value():
    assert not mdgen.looks_personal("Owner: Parks team")


def test_plain_name_is_hidden_only_beside_an_identity_field():
    def names(*labels):
        rows = [("Sample",) * len(labels)]
        return mdgen.profile([(label, "", "String", None) for label in labels], rows)[0]["personal"]

    assert names("name", "national_id") and names("name_ar", "date_of_birth") and names("Name", "id_no")
    assert names("name", "login") and names("name", "user_name")
    assert names("\u0627\u0644\u0627\u0633\u0645", "\u0631\u0642\u0645 \u0627\u0644\u0647\u0648\u064a\u0629")
    assert not names("name", "phone") and not names("street_name", "national_id")


@pytest.mark.parametrize("text", [
    "2024-05-01 10:00:00", "2024-05-01T10:00:00+03:00", "01-12-2024 09:15", "20240501 10:30",
    "2024-01-01 - 2024-12-31", "21.42251234", "24.713612, 46.675300", "POINT (50.1034567 26.4207123)",
    "41.0097401595 31.1711706981", "268337.289, 2888664.644", "{5B5DFF53-1640-821F-D6D1-A15DE54BEB0D}",
])
def test_dates_coordinates_and_guids_in_text_stay_visible(text):
    item = column(text)
    assert not item["personal"] and item["values"] == [[text, 1]]


@pytest.mark.parametrize("text", [
    "50.123.4567", "50.1234 567", "2012-12-12 34", "1.234.567.890", "2024-05-01 10:00 call 0501234567",
    "21.42251234 0501234567", "966.501234567",
    "+160.5975.5443", "+974 3864.0020", "+9743864.0020", "+160.5975 5443", "+91 21.11.2080.73",
])
def test_private_numbers_near_or_shaped_like_measurements_stay_hidden(text):
    assert column(text)["personal"]


def test_large_quantities_keep_statistics_but_their_text_is_screened():
    for label in ("Shape_Area", "population", "MAX_POP310", "osm_id", "OBJECTID"):
        assert column(1, 1_500_000_000, title=label, kind="Double")["range"] == [1, 1_500_000_000]
    assert column(1, 1_500_000_000, title="reference", kind="Double")["personal"]
    assert column("0501234567", title="area")["personal"]


def test_owner_categories_and_road_names_stay_visible_but_screened():
    for name, alias in [("owner_type", ""), ("OWNTYPE", "Owner Type"), ("phone_count", ""),
                        ("OWNER_OCC", ""), ("OWNERORMANAGINGAGENCY", ""),
                        ("FULLNAME", "Full Road Name")]:
        assert column("Public", title=name, alias=alias)["values"] == [["Public", 1]]
        assert column("0501234567", title=name, alias=alias)["personal"]
    assert column("opaque", title="FULLNAME")["personal"]
    assert column("opaque", title="owner_type", alias="Owner name")["personal"]


def coded_layer(rows=((1, 3), (2, 5), (7, 5)), **changes):
    item = layer(list(rows), [("material", "Material", "SmallInteger", {1: "PVC", 2: "Iron", 3: "Clay"}),
                              ("size", "size", "SmallInteger", None)])
    subtypes = {"field": "material", "items": [
        {"code": 1, "name": "Main", "fields": [
            {"field": "size", "domain": {"name": "MainSize", "kind": "range", "range": [100, 900]}, "codes": {}}]},
        {"code": 2, "name": "Lateral", "fields": [
            {"field": "size", "domain": {"name": "SideSize", "kind": "coded"}, "codes": {5: "Five", 6: "Six"}}]}]}
    domains = {"material": {"name": "PipeMaterial", "kind": "coded"}, "size": {"varies_by_subtype": True}}
    return mdgen.attach_domains(item, changes.get("domains", domains), changes.get("subtypes", subtypes))


def test_codes_keep_unused_and_undeclared_values():
    field = coded_layer()["fields"][0]
    assert field["codes"] == [
        {"code": 1, "label": "PVC", "count": 1}, {"code": 2, "label": "Iron", "count": 1},
        {"code": 3, "label": "Clay", "count": 0}, {"code": 7, "label": None, "count": 1}]
    assert sorted(map(str, dict(field["values"]))) == ["7", "Iron", "PVC"]
    many = column(*range(1, 40), kind="Integer", labels={1: "Low"})
    assert many["codes"] == [{"code": 1, "label": "Low", "count": None}]


def test_two_codes_with_one_label_stay_apart():
    field = column("A", "B", "B", labels={"A": "Open", "B": "Open"})
    assert [(c["code"], c["count"]) for c in field["codes"]] == [("A", 1), ("B", 2)]
    assert field["values"] == [["Open", 3]]


def test_long_code_lists_are_reported_and_never_cut_silently():
    labels = {n: f"Name {n}" for n in range(mdgen.MAX_CODES + 1)}
    item = {"name": "Assets", "geometry": "table", "count": 1, "notes": [],
            "fields": [column(4, kind="Integer", labels=labels)]}
    mdgen.attach_domains(item, {})
    field, = item["fields"]
    assert "codes" not in field and field["codes_omitted"] == mdgen.MAX_CODES + 1
    assert item["notes"] == [mdgen.CODES_OMITTED]
    assert "251 codes, not listed" in mdgen.field_table({}, item)


def test_sensitive_unused_code_or_domain_is_withheld():
    assert column("A", labels={"A": "Open", "someone@example.invalid": "Closed"})["personal"]
    item = coded_layer(domains={"size": {"name": "Limit", "kind": "range", "range": [0, 1012345678]},
                                "material": {"name": "someone@example.invalid", "kind": "coded"}})
    assert all("domain" not in field for field in item["fields"])


def test_people_can_read_codes_domains_and_subtypes():
    text = mdgen.layer_text(ANSWERS, coded_layer())["description"]
    assert "1 = PVC (1)<br/>\n2 = Iron (1)<br/>\n7 = no label (1)<br/>\n3 = Clay (0)</td>" in text
    assert "Domain depends on the subtype" in text
    assert ">Lateral</td> " in text and ">size: Domain SideSize (5 = Five, 6 = Six)</td>" in text
    assert "size: Domain MainSize: allowed 100 – 900" in text


def test_personal_fields_leave_the_subtypes():
    item = coded_layer()
    item["fields"][1]["personal"] = True
    assert all(not entry["fields"] for entry in mdgen.visible_subtypes(item)["items"])
    item["fields"][0]["personal"] = True
    assert mdgen.visible_subtypes(item) is None and mdgen.subtype_table(item) == ""


def test_large_codes_are_printed_as_stored():
    assert "120300 = Orchard" in mdgen.field_table({}, dict(
        coded_layer(), fields=[column(120300, kind="Integer", labels={120300: "Orchard"})]))


def test_tags_suit_a_portal_search():
    answers = dict(ANSWERS, keywords_en=["water  supply", "<b>pipes</b>"], area_en="North, South",
                   topic_category="utilitiesCommunication")
    item = dict(coded_layer(), name="Network\\Water_Pipes")
    words = mdgen.tags(answers, [item])
    assert words == ["water supply", "b pipes /b", "North", "South", "utilities", "communication", "Water Pipes",
                     "Main", "Lateral"]
    assert ", ".join(words).split(", ") == words
    many = dict(answers, keywords_en=[f"word {n}" for n in range(40)])
    assert len(mdgen.tags(many, [item])) == mdgen.MAX_TAGS
    assert mdgen.layer_text(many, item)["tags"][-1] == "Points"


# Elements and attributes from the "Supported HTML" page of ArcGIS Enterprise, limited to those used here.
# h3 is supported there, but publishing a service from ArcGIS Pro removes it.
PORTAL_HTML = {"p": {"style"}, "b": set(), "br": set(), "table": {"style"}, "tr": set(), "th": {"style", "width"},
               "td": {"style", "valign"}, "a": {"href"}}
# Esri's published sanitizer 4.2.0 keeps these style properties.
PORTAL_STYLES = {"border-collapse", "width", "padding", "border-bottom", "text-align", "margin", "font-size",
                 "background-color"}


def test_portal_accepts_the_generated_markup():
    answers = dict(ANSWERS, licence="", licence_id="CC-BY-4.0", limitations="Use < 5 m & check",
                   source_url="https://example.com/data?a=1&b=2")
    found = []

    class Reader(HTMLParser):
        def handle_starttag(self, tag, attributes):
            found.append(tag)
            assert {name for name, _ in attributes} <= PORTAL_HTML[tag]
            assert all(value.startswith(("http://", "https://")) for name, value in attributes if name == "href")
            assert {rule.split(":")[0] for name, value in attributes if name == "style"
                    for rule in value.split(";")} <= PORTAL_STYLES

    terms = mdgen.use_limitations(answers)
    for text in (mdgen.description(answers, [coded_layer()]), terms):
        Reader().feed(text)
    assert set(found) == set(PORTAL_HTML)
    assert "<p>Use &lt; 5 m &amp; check</p>" in terms
    assert len(mdgen.summary(dict(answers, purpose_en="word " * 900), [coded_layer()])) <= 2048


def test_description_survives_publishing_as_a_service():
    answers = dict(ANSWERS, source_url="https://example.com/data?a=1&b=2", licence="", licence_id="CC-BY-4.0")
    text = mdgen.description(answers, [coded_layer()])
    # Publishing breaks a link with an escaped character, so that URL stays as text.
    assert "<b>Source URL</b>: https://example.com/data?a=1&amp;b=2</p>" in text
    assert '<a href="https://creativecommons.org/licenses/by/4.0/' in text

    # A service description is the same text without markup. Words must not run together.
    class Text(HTMLParser):
        found = ""

        def handle_data(self, data):
            self.found += data

    reader = Text()
    reader.feed(text)
    assert reader.found.startswith("Count mature trees.\nThis map has 1 layer: ")
    assert "\nField Values\n" in reader.found
    assert not re.search(r"</(?:p|td|th|tr)><(?!/)", text)


def test_portal_does_not_cut_the_summary_or_credits_at_a_less_than_sign():
    answers = dict(ANSWERS, purpose_en="Check trees > 5 m & plan visits < 30 days apart, size <=4", source="Survey <2 km")
    item = dict(coded_layer(), name="Trees <5 m")
    text = mdgen.summary(answers, [item])
    assert text.startswith("Check trees > 5 m & plan visits less than 30 days apart, size at most 4.")
    assert mdgen.credits(answers) == "Parks — Survey less than 2 km"
    assert mdgen.layer_text(answers, item)["summary"].startswith("Trees less than 5 m: 3 points.")
    assert "visits &lt; 30 days" in mdgen.description(answers, [item])


def test_descriptions_are_closed_markup():
    # ArcGIS Pro shows the raw markup of a whole description when one tag, such as a line break, is left open.
    item = coded_layer()
    for text in (mdgen.description(ANSWERS, [item]), mdgen.layer_text(ANSWERS, item)["description"]):
        assert "<br/>" in text
        ElementTree.fromstring(f"<div>{text}</div>")


def test_boxes_state_the_place_the_checks_and_the_changes():
    item = layer([(5, "Oak", "x")] * 3, [("height_m", "", "Double", None), ("species", "", "String", None),
                                         ("owner_name", "", "String", None)])
    item.update(name="Trees", count=3, extent_wgs84=[-5.0, 10.0, 3.0, 10.0], crs="WGS 84", geometry_check="done",
                geometry_problems=2, empty_shapes=1, filtered=False, joined=False,
                places=[{"field": "zone", "to": "Zones", "checked": 3, "outside": 0, "unmatched": 0, "middle": False},
                        {"field": "block", "to": "Blocks", "checked": 2, "outside": 1, "unmatched": 1, "middle": False}],
                changes={"since": "2026-01-01", "lines": [mdgen.count_change({"geometry": "points", "count": 3}, 1200)]})
    answers = dict(ANSWERS, classification="Public")
    text = mdgen.layer_text(answers, item)["description"]
    for line in ("5.000 west to 3.000 east, 10.000 north", "All 3 points are inside their area in Zones, according to zone",
                 "1 of 2 points are outside their area in Blocks, according to block. 1 more could not be checked", "2 geometry problems",
                 "1 record without a shape", "3 points, 1,197 fewer than before", "100% of the values are filled",
                 "Classification: Public", "Classified as Public, but the data holds personal values in owner_name"):
        assert line in text
    assert "No geometry problems" not in text and text.index("Security and privacy") < text.index("On the map")
    assert "Classified as Public" not in mdgen.description(dict(answers, classification="Restricted"), [item])


def test_a_layer_is_never_called_free_of_personal_data():
    item = layer([("Oak",)], [("species", "", "String", None)])
    assert "No personal fields were found. The check can miss some." in mdgen.description(ANSWERS, [item])


def test_one_gap_never_reads_as_complete():
    fields = [{"rows": 5000, "filled": 4999}]
    assert mdgen._filled_share({"fields": fields}) == "99.9% of the values are filled"
    assert mdgen._filled_share({"fields": [{"rows": 0, "filled": 0}]}) == ""
    assert mdgen._filled_share({"fields": [{"rows": 4, "filled": 4, "missing": [{"count": 1}]}]}).startswith("75%")


@pytest.mark.parametrize("low,high,text", [(-3, -1, "1.000 to 3.000 west"), (0, 2, "0.000 to 2.000 east"),
                                           (-2, 0, "0.000 to 2.000 west"), (4, 4.0001, "4.000 east")])
def test_coordinates_name_their_side(low, high, text):
    assert mdgen._span(low, high, ("west", "east")) == text


@pytest.mark.parametrize("different,start", [(0, "area_km2 matches the area drawn on the map"),
    (2, "area_km2 differs by more than 5% from the area drawn on the map in 2 of 9 polygons: "
        "it says 1 to 2.5 km\u00b2, and the map shows 3.786 km\u00b2")])
def test_a_stored_area_is_compared_in_words(different, start):
    item = layer([(1.0,)], [("area_km2", "", "Double", None)])
    item.update(geometry="polygons", count=9)
    mdgen.suggest_fields([item])
    result = {"field": "area_km2", "checked": 9, "different": different, "stored": [1.0, 2.5], "drawn": [3.7857, 3.7861]}
    assert mdgen._size_text(ANSWERS, item, result) == start


def test_a_date_can_have_year_in_its_name():
    field = column(dt.date(2020, 1, 1), dt.date(2021, 1, 1), kind="DateOnly")
    field["name"] = "year_start"
    assert mdgen._value_lines(field) == ["2020-01-01 to 2021-01-01"]


def test_a_number_that_names_something_keeps_every_digit():
    field = column(*[4815162342.0 + n for n in range(40)] * 2, kind="Double")
    assert mdgen._value_lines(dict(field, name="zone_id", stats={})) == ["4815162342 to 4815162381"]
    assert mdgen._fmt(123456789.0, 7) == "123,456,789" and mdgen._fmt(1234.56789, 7) == "1,234.568"


@pytest.mark.parametrize("geometry,count,text", [("points (Z)", 5, "5 points (Z)"), ("polygons (Z, M)", 1, "1 polygon (Z, M)"),
                                                 ("multipatch", 5, "5 multipatches"), ("table", 1, "1 record")])
def test_the_size_of_a_layer_reads_well(geometry, count, text):
    assert mdgen._size({"geometry": geometry, "count": count}) == text


def test_few_values_are_never_called_many():
    assert mdgen._value_lines(column(*["x" * 150] * 5, kind="String")) == ["One value"]
    assert mdgen._value_lines(column(*["N/A"] * 5, kind="String")) == ["N/A means no value (5 records)"]


@pytest.mark.parametrize("name,label", [
    ("OWNERID", True), ("geoid10", True), ("bin", True), ("census_tract", True), ("house_number", True), ("cod_mun", True),
    ("amount_paid", False), ("winning_bid", False), ("total_number", False), ("population_number", False), ("grid", False),
    ("district_count", False), ("height", False), ("dist_to_route", False), ("crimes_by_district", False), ("households_by_zip", False), ("zip_pop", False), ("route", True), ("area_code", True), ("zip_area", False), ("fiscal_year_id", True),
    ("status", True), ("land_use_class", True), ("vessel_type", True), ("class_size", False),
    ("kwh_month", False), ("zip_income", False), ("zip_households", False), ("code_violations", False), ("trips_route", False), ("code_insee", True)])
def test_only_names_and_codes_lose_the_median(name, label):
    field = dict(column(*range(10000, 10040), kind="Integer"), name=name, alias=name, stats={"median": 10020})
    assert mdgen._value_lines(field) == (["10000 to 10039"] if label else ["10,000 to 10,039", "Median 10,020"])


def test_an_unknown_year_leaves_the_others_readable():
    field = dict(column(0, *range(1950, 2001), kind="Integer"), name="built", alias="Year built", stats={"median": 1975})
    assert mdgen._value_lines(field) == mdgen._value_lines(dict(field, stats={})) == ["0 to 2000"]


def test_different_values_look_different():
    assert mdgen._value_lines(column(*[1000000.1 + n / 100 for n in range(30)], kind="Double")) == [
        "1,000,000.1 to 1,000,000.39"]
    assert mdgen._value_lines(column(dt.datetime(2026, 1, 1, 8, 30, 5), dt.datetime(2026, 1, 1, 8, 30, 50), kind="Date")) == [
        "2026-01-01 08:30:05 to 2026-01-01 08:30:50"]
    assert mdgen._value_lines(column(1.00000001, 1.00000002, 1.00000001, kind="Double"))[0] == "1.00000001 (2)"


@pytest.mark.parametrize("value,text", [(1e-10, "0.0000000001"), (-5e-11, "-0.00000000005"), (2.93e-9, "0.00000000293")])
def test_tiny_numbers_keep_their_value(value, text):
    assert mdgen._fmt(value, 7) == text


def test_an_empty_personal_field_holds_nothing_to_check():
    item = layer([("Oak", None)], [("species", "", "String", None), ("email", "", "String", None)])
    text = mdgen.description(dict(ANSWERS, classification="Public"), [item])
    assert "Classified as Public" not in text and "Personal values are not shown" in text


def test_a_long_table_leaves_the_warnings_and_later_layers():
    wide = layer([("Oak",)], [("tree", "Species", "String", None)])
    wide["fields"] *= 4000
    wide["geometry_problems"] = 5
    later = dict(layer([("Ash",)], [("bush", "Shrub", "String", None)]), name="Shrubs")
    text = mdgen.description(ANSWERS, [wide, later])
    assert "5 geometry problems" in text and "Shrubs" in text and "bush</td>" in text and "Some details were omitted" in text
    assert "tree</td>" not in text and len(text.encode()) <= mdgen.MAX_DESCRIPTION


def test_long_terms_fit_beside_the_fields():
    answers = dict(ANSWERS, limitations="Use < 5 m. " * 7000, lineage="Drawn. " * 9000, source_url="https://example.com/" + "a" * 70000)
    text = mdgen.description(answers, [layer([("Oak",)], [("tree", "Species", "String", None)])])
    assert len(text.encode()) <= mdgen.MAX_DESCRIPTION and "tree</td>" in text and "<b>Limitations</b>: Use" in text
    ElementTree.fromstring(f"<div>{text}</div>")


def test_digits_before_the_point_are_never_rounded_away():
    assert mdgen._fmt(12345678.9, 7) == "12,345,679" and mdgen._fmt(-9876543210.7, 7) == "-9,876,543,211"


def test_a_long_code_list_is_no_measurement():
    field = column(*[100 + 30 * n for n in range(8)] * 2, kind="Integer", title="land_use", labels={n: f"Use {n}" for n in range(1, 401)})
    text = " ".join(mdgen._value_lines(dict(field, stats={"median": 205})))
    assert "Use 130 (2)" in text and "Median" not in text and "400 codes, not listed" in text


@pytest.mark.parametrize("name,meaning", [("bldg_height_m", "Building height"), ("hh_km2", ""), ("length_in_m", "Length"), ("lat_ms", ""), ("cost_per_kwh", ""), ("price_kwh", ""), ("cost_per_usd", ""), ("energy_kwh", "Energy"), ("bldg_usd", ""), ("max_psi", ""), ("avg_kbps", ""), ("wind_kts", "Wind"), ("volume_ha", ""), ("energy_ha", ""), ("power_km", ""), ("volume_m3", "Volume"), ("length_km", "Length"),
                                          ("area_km2", "Area"), ("bldgs_ha", ""), ("trees_pct", "Percentage of trees")])
def test_a_count_per_area_is_not_the_thing_counted(name, meaning):
    hint = mdgen.suggestion(name, name, "Double", table=mdgen.meanings.Table([name])) or {"meaning": ""}
    assert hint["meaning"] == meaning


def test_a_french_measurement_keeps_its_meaning_beside_a_unit():
    names = ["id_arbre", "espece", "etat", "hauteur_cm", "circonference_cm", "quartier", "arbres_ha"]
    table = mdgen.meanings.Table(names)
    found = [(mdgen.suggestion(name, name, "Double", table=table) or {"meaning": ""})["meaning"] for name in names]
    assert found[3:5] == ["Height", "Circumference"] and not found[-1]


def test_a_box_never_stands_under_the_heading_of_another_layer():
    layers = [dict(layer([("Oak",)], [("tree", "", "String", None)]), name=f"L{n:03d}", crs=f"System {n:03d}")
              for n in range(130)]
    for size in range(150, 420, 30):
        text = mdgen.description(dict(ANSWERS, owner="x" * size), layers)
        parts = re.split(r"<b>L(\d{3})", text)[1:]
        assert len(text.encode()) <= mdgen.MAX_DESCRIPTION and len(parts) > 20
        for number, body in zip(parts[::2], parts[1::2]):
            assert set(re.findall(r"System (\d{3})", body)) <= {number}


def test_only_markers_are_cut_from_the_warnings():
    item = layer([("Oak",)], [("tree", "", "String", None)])
    item["places"] = [{"field": f"zone_{n}", "to": "Zones", "checked": 5, "outside": 1, "unmatched": 0, "middle": True}
                      for n in range(9)]
    item["fields"] += [{"name": f"m{n}", "type": "Double", "rows": 9, "filled": 9, "missing": [{"value": -999, "count": 1}]}
                       for n in range(9)]
    text = mdgen.check_box(ANSWERS, item)
    assert text.count("have their middle outside") == 9 and text.count("holds -999") == 6
    assert "3 more fields hold such a marker" in text


def test_the_owner_can_forbid_scraping():
    item = layer([("Oak",)], [("tree", "", "String", None)])
    forbidden = dict(ANSWERS, prohibit_copying=True)
    for text in (mdgen.description(forbidden, [item]), mdgen.layer_text(forbidden, item)["description"],
                 mdgen.use_limitations(forbidden)):
        assert "scraping, bulk downloading, copying or redistributing this data is prohibited" in text
    for answers in (ANSWERS, dict(ANSWERS, prohibit_copying=False)):
        assert "scraping" not in mdgen.description(answers, [item]) + mdgen.use_limitations(answers)
    assert mdgen.contradicts_licence(dict(forbidden, licence_id="CC0-1.0")) and not mdgen.contradicts_licence(forbidden)


def test_a_very_large_map_keeps_its_purpose():
    layers = [dict(layer([("Oak",)], [("tree", "", "String", None)]), name=f"Region {n % 9}\\District\\Inventory of trees {n:05d}")
              for n in range(1100)]
    text = mdgen.description(dict(ANSWERS, limitations="word " * 5000), layers)
    assert ANSWERS["purpose_en"] in text and "This map has 1100 layers" in text and "1,075 more" in text


def test_a_meaning_that_mentions_a_code_is_no_code():
    field = dict(column(*range(10000, 10040), kind="Integer", title="zip_area_m2"), stats={"median": 10020},
                 suggested={"meaning": "ZIP code area"})
    assert mdgen._value_lines(field, unit="m\u00b2") == ["10,000 to 10,039 m\u00b2", "Median 10,020"]
    assert mdgen._value_lines(dict(field, name="median_rent", alias="Median rent by zip code"))[1:] == ["Median 10,020"]


def test_a_label_that_depends_on_the_subtype_says_so():
    field = dict(column(1, 1, kind="Integer", labels={1: "Trimmed / Dense"}), domain={"varies_by_subtype": True})
    assert mdgen._value_lines(field) == ["1 = Trimmed / Dense (2)", "Domain depends on the subtype"]


def test_a_size_that_is_rarely_filled_is_not_called_right_everywhere():
    item = dict(layer([(1.0,)], [("area_km2", "", "Double", None)]), geometry="polygons", count=1000)
    result = {"field": "area_km2", "checked": 1, "different": 0, "stored": None, "drawn": None}
    assert mdgen._size_text(ANSWERS, item, result).endswith("on the map (1 of 1,000 polygons compared)")


def test_long_terms_and_purposes_are_shortened_and_not_dropped():
    item = layer([("Oak",)], [("tree", "", "String", None)])
    answers = dict(ANSWERS, purpose_en="Count trees. " * 5000, limitations="https://example.com/terms applies. " + "Credit us. " * 5000)
    text = mdgen.description(answers, [item])
    assert "Count trees." in text and "This map has 1 layer" in text and "https://example.com/terms applies" in text
    assert text.count("(shortened)") == 2 and len(text.encode()) <= mdgen.MAX_DESCRIPTION


@pytest.mark.parametrize("name,amount", [("kwh_year", True), ("consumption_year", True), ("year_total", True), ("max_year", False), ("year", False)])
def test_an_amount_for_each_year_is_no_calendar_year(name, amount):
    field = dict(column(*range(1007, 2393, 30), kind="Integer"), name=name, alias=name, stats={"median": 1700})
    assert mdgen._value_lines(field) == (["1,007 to 2,387", "Median 1,700"] if amount else ["1007 to 2387"])


@pytest.mark.parametrize("name", ["tax_year", "value_year", "sale_price_year"])
def test_the_year_of_an_amount_is_a_year(name):
    field = dict(column(*range(1950, 2024), kind="Integer"), name=name, alias=name, stats={"median": 1990})
    assert mdgen._value_lines(field) == ["1950 to 2023"]


@pytest.mark.parametrize("name,coded", [("landuse", True), ("grade", True), ("num_floors", False), ("bedrooms", False), ("height", False)])
def test_classes_without_a_domain_are_listed(name, coded):
    field = dict(column(*[11, 12, 21, 22, 31, 41, 52] * 9, kind="Integer"), name=name, alias=name, stats={"median": 22, "unique": 7})
    lines = mdgen._value_lines(field)
    assert ("11 (9)" in " ".join(lines)) is coded and any(line.startswith("Median") for line in lines) is not coded


def test_a_projected_coordinate_has_no_median():
    field = dict(column(*(1000.5 + n for n in range(40))), name="x_coord", stats={"median": 1020})
    assert not any(line.startswith("Median") for line in mdgen._value_lines(field))


def test_no_layer_loses_its_warnings():
    layers = []
    for n in range(150):
        item = layer([("a@b.co",) * 7], [(f"owner_email_{k}_with_a_long_name", "", "String", None) for k in range(7)])
        layers.append(dict(item, name=f"Layer {n:03d}"))
    mdgen.suggest_fields(layers)
    text = mdgen.description(dict(ANSWERS, classification="Public"), layers)
    assert "omitted" in text and 0 < text.count("Check these") == text.count("<b>Layer ") < 150
    assert len(text.encode()) <= mdgen.MAX_DESCRIPTION


@pytest.mark.parametrize("name,meaning,year", [("YEARBUILT", "Year built", True), ("bouwjaar", "Year of construction", True),
                                               ("cons_an", "Consumption per year", False)])
def test_the_meaning_can_say_that_a_number_is_a_year(name, meaning, year):
    field = dict(column(*range(1950, 1990), kind="Integer"), name=name, alias=name, suggested={"meaning": meaning})
    assert mdgen._value_lines(field)[0] == ("1950 to 1989" if year else "1,950 to 1,989")


def test_a_range_of_times_shows_both_ends_alike():
    ends = [dt.datetime(2024, 1, 1), dt.datetime(2024, 1, 1, 0, 0, 30)]
    field = dict(column(*ends, kind="Date"), name="seen", alias="seen", values=None, range=ends)
    assert mdgen._value_lines(field)[0] == "2024-01-01 00:00:00 to 2024-01-01 00:00:30"


@pytest.mark.parametrize("text, expected", [
    ("Depth of the well below ground.", "Depth of the well below ground"),
    ("&lt;p&gt;Depth of the <b>well</b>&lt;/p&gt;", "Depth of the well"),
    ("Depth of the well. Measured once a year.", "Depth of the well. Measured once a year."),
    ("Depth of the well. " + "Measured from the top of the casing. " * 9, "Depth of the well. " + "Measured from the top of the casing. " * 5 + "Measured from the top of the casing."),
    ("wdpth", ""), ("WDPTH", ""), ("Well depth", ""), ("N/A", ""), ("See the data dictionary", ""), ("No description provided", ""),
    ("Internal feature number.", ""), ("Length of feature in internal units.", ""), ("Profondeur du puits", ""), ("\u0639\u0645\u0642", ""),
    ("Fragen an team@example.org", ""), ("Depth, see https://example.org", ""), ("7", ""), ("", ""), (None, ""), ("depth " * 90, "")])
def test_which_definitions_can_be_shown(text, expected):
    assert mdgen.source_definition("wdpth", "Well depth", text) == expected


def _with_definition(text, name="kind", alias="", answers=None, kind="String"):
    layer = {"name": "Plots", "fields": mdgen.profile([(name, alias, kind, None)], [("Invented",)])}
    layer["fields"][0]["_definition"] = (text, text)
    mdgen.suggest_fields([layer], answers)
    assert "_definition" not in layer["fields"][0]
    return layer["fields"][0]


def test_a_definition_comes_after_shared_defaults_and_before_the_alias():
    text = "Way in which the plot is used"
    assert _with_definition(text, alias="Use type")["suggested"]["basis"] == "source metadata"
    assert _with_definition(text, answers={"kind": {"meaning": "Class of use"}})["suggested"]["meaning"] == "Class of use"
    assert _with_definition("", alias="Use type")["suggested"]["basis"] == "data source"


def test_a_definition_of_a_person_hides_the_values_even_when_another_meaning_is_shown():
    for answers in (None, {"kind": {"meaning": "Class of use"}}):
        field = _with_definition("Name of the owner", answers=answers)
        assert field["personal"] and "values" not in field and "distinct" not in field
    assert not _with_definition("Name of the park")["personal"]


@pytest.mark.parametrize("text", [
    "Inspector who approved the permit", "Person responsible for the asset", "Who made the visit", "Name of the person who made the visit",
    "Name of the owner. Questions to team@example.org", "Phone number of the facility", "Name of the inspector who signed",
    "Name of inspector conducting the inspection", "Name of tenant occupying unit", "Surveyor's name", "Contractor name per permit",
    "Name of the owner and account status", "Name of the person or company holding the permit", "Observer who recorded the sighting",
    "Technician who installed the meter", "Contact name", "Contact person for the facility", "Contact phone number", "Contact email",
    "Contact name and phone number for the site", "Name of contact", "Owner", "Owner of the parcel", "Owner name", "Mailing address of the property",
    "Contact Name", "Phone Number", "Email Address", "Contact Person", "Contact Phone Number", "Contact Name for the facility",
    "Phone Number of the facility", "Last name", "First name", "Full name", "Middle initial", "Birthday", "SSN", "DOB",
    "Name of the assigned inspector", "Name of field inspector", "Name of the surveying technician", "Name of the property's owner",
    "Name(s) of owner", "Initials of data collector", "Project manager", "Point of contact", "Second owner",
    "Owner of the property per county records", "Number of the passport", "Installed in 2020. Owner of the parcel",
    "Name of the owner from the tax roll", "Name of the owner is taken from the tax roll", "Name of the owner - from tax roll", "Name of the applicant shown on the permit",
    "Owner from the tax roll", "Verified by the field inspector", "Assigned to the maintenance technician", "Name of the geologist who logged the well",
    "Name of the head of household", "Number of the contact person", "Contact Mailing Address for the facility", "Tenant of the main building", "This field is the owner of the parcel",
    "\u0627\u0633\u0645 \u0645\u0627\u0644\u0643 \u0642\u0637\u0639\u0629 \u0627\u0644\u0623\u0631\u0636", "\u0631\u0642\u0645 \u0647\u0648\u064a\u0629 \u0645\u0627\u0644\u0643 \u0627\u0644\u0639\u0642\u0627\u0631", "\u0631\u0642\u0645 \u062c\u0648\u0627\u0644 \u0645\u0627\u0644\u0643 \u0642\u0637\u0639\u0629 \u0627\u0644\u0623\u0631\u0636", "\u0627\u0633\u0645 \u0627\u0644\u0645\u0641\u062a\u0634 \u0627\u0644\u0630\u064a \u0632\u0627\u0631 \u0627\u0644\u0645\u0648\u0642\u0639", "\u062a\u0627\u0631\u064a\u062e \u0645\u064a\u0644\u0627\u062f \u0645\u0627\u0644\u0643 \u0642\u0637\u0639\u0629 \u0627\u0644\u0623\u0631\u0636",
    "Owner of the property (individual or company)", "Owner of the parcel in county records", "Private owner of the land", "Owner of the property in the city",
    "Enter the owner's name", "Enter the full name of the property owner", "Same as owner name", "See owner name", "Name of owner 2",
    "This field contains the owner of the parcel", "This field contains the mailing address of the property", "Contains the property address",
    "Contact First Name for the facility", "Contact Cell Phone for the site", "Contact Details for the site", "Parent's name", "Edited by user",
    "Number of the employee who made the visit", "Badge no. of the inspector", "Name of the registered agent",
    "Date of birth", "Last edited by", "User who last edited the record", "ID number of the employee", "Employee ID",
    "Text of the record. " * 20 + "Holds the name of the owner."])
def test_a_definition_about_a_person_hides_the_values(text):
    assert _with_definition(text)["personal"]


@pytest.mark.parametrize("text", [
    "Contact the GIS department for more information", "Percent of owner-occupied housing units", "Flood zone. Contact the office for details",
    "Number of people living in the tract", "Date the record was last edited by the county", "Unique identifier assigned by the county",
    "Primary key for table lookup. Assigned by table creator.", "National identifier of the station", "Height of each individual tree",
    "Unique identifier for each individual feature", "Street name portion of the address", "Type of owner of the road",
    "Owner of the road, such as city, county or state", "Height in feet as reported by the owner", "Number of mobile homes in the tract",
    "Percent of housing units occupied by the owner", "Cell number in the grid", "User comments about the hydrant", "Resident population in 2020",
    "Name of the park", "Name of the owner agency", "Type of telephone pole", "Total number of owners", "Registered voters in the precinct", "Date the inspector visited the site", "Date the contractor finished the work",
    "Depth the driller reported", "Species the observer identified", "Date the owner purchased the property", "Whether the owner is responsible for maintenance",
    "Is the property owner occupied", "Name of the geologic member", "Member of the geologic formation", "Sampler used to collect the sample",
    "Hydrant status. Please email corrections to the GIS department", "\u062a\u0627\u0631\u064a\u062e \u0632\u064a\u0627\u0631\u0629 \u0627\u0644\u0645\u0641\u062a\u0634 \u0644\u0644\u0645\u0648\u0642\u0639 \u0627\u0644\u0645\u064a\u062f\u0627\u0646\u064a", "\u0627\u0633\u0645 \u0627\u0644\u062d\u064a \u0627\u0644\u0630\u064a \u062a\u0642\u0639 \u0641\u064a\u0647 \u0627\u0644\u0642\u0637\u0639\u0629",
    "Parent ID", "Parent identifier", "Assessor Identification Number",
    "Tax parcel ID from the county assessor", "Document number from the recorder", "Collected by GPS", "Created by digitizing aerial photos",
    "Created by Public Works", "Reviewed by staff (Y/N)", "Approved by council", "Last updated by the city on this date", "Name of the operator", "Operator of the well", "Operator",
    "Name of the user district", "Name of the resident parking zone", "Name of the school attended by students", "Contact Springfield Public Works for details", "Year the structure was built, as entered by the user"])
def test_a_definition_about_something_else_hides_nothing(text):
    assert not _with_definition(text)["personal"]


@pytest.mark.parametrize("text", [
    "Definition not available", "None provided", "Unknown at this time", "Description of field", "Same as above", "Self-explanatory", "Calculated field",
    "Not used", "No longer used", "Required", "Attribute", "Date field", "String field", "Text field, length 50", "User-defined", "Field added by user", "Decimal degrees", "4 digit year", "Yes/No", "0 = no, 1 = yes",
    "Not applicable to this dataset", "To be determined", "No data", "Unknown value", "Coded values", "Text, 50 characters", "This is a field",
    "Zones listed at gis.example.us/zones", "Zones listed at WWW.EXAMPLE.ORG", "Call (555) 123-4567 about zone",
    "Zones from \\\\server\\gis\\zones.gdb", "Zones from C:\\gis\\zones.shp", "Zones listed at codes.example.org/zones",
    "Flood zone, listed at www.example.org/codes", "Flood zone of the site. Contact: Jane Example"])
def test_a_placeholder_or_an_address_is_no_meaning(text):
    field = _with_definition(text, name="insp_date", kind="Date")
    assert field["suggested"]["meaning"] == "Date of the inspection"


@pytest.mark.parametrize("text", ["Slope class: Low <10, Medium 10-20, High >20 percent", "Depth class: 1 if depth < 5 m, 2 if depth > 5 m"])
def test_comparison_signs_in_a_definition_stay(text):
    assert _with_definition(text)["suggested"]["meaning"] == text


def test_a_definition_that_says_less_than_the_rule_is_not_used():
    assert _with_definition("Latitude", name="lat", kind="Double")["suggested"]["meaning"] == "Latitude of the location"


@pytest.mark.parametrize("hidden,shown", [
    (["ps_nom", "ps_prenom"], ["nom"]), (["nombre", "apellidos"], ["calle"]), (["nombres", "apellido_paterno"], []),
    (["nome", "cognome"], ["via"]), (["nome", "sobrenome"], []), (["nom", "prenom1"], []), (["nom_1", "prenom_1"], []),
    (["nom_famille"], []), (["name", "Vorname"], ["ort"]), (["Pr\u00e9nom", "Nom"], []), ([], ["name", "nombre"]),
    (["prenom"], ["nombre", "annee"])])
def test_european_names_of_people_are_personal(hidden, shown):
    names = [*hidden, *shown]
    for labels in ([(name, name) for name in names], [(f"c{n}", name) for n, name in enumerate(names)]):
        fields = mdgen.profile([(name, alias, "String", {}) for name, alias in labels], [tuple("ab"[n % 2] for n in range(len(names)))])
        assert [field["personal"] for field in fields] == [True] * len(hidden) + [False] * len(shown)


@pytest.mark.parametrize("name", ["idade", "hausnummer", "idrante", "identiteit"])
def test_a_word_that_begins_with_id_is_no_key(name):
    field, = mdgen.profile([(name, "", "Integer", {})], [(n,) for n in range(3, 33)])
    assert not field.get("key")


def test_statistics_about_births_stay_and_a_lone_sign_is_no_value():
    assert not mdgen.personal_name("birth_order") and mdgen.personal_name("birth_date") and mdgen.personal_name("birth_place")
    field, = mdgen.profile([("state", "", "String", {})], [("open",), ("-",), ("undefined",), ("closed",)])
    assert [item["value"] for item in field["missing"]] == ["-", "undefined"] and field["values"] == [["closed", 1], ["open", 1]]
    for others in ([], [(f"n{n}",) for n in range(40)]):
        field, = mdgen.profile([("sign", "", "String", {})], [*others, ("+",), ("-",), ("+",)])
        assert not field.get("missing")
