# SPDX-License-Identifier: Apache-2.0
"""Meanings come from known words only. An unknown or doubtful name stays with the author."""
import time

import pytest

from metadata_author import glossary, mdgen, meanings

ANSWERS = {"title_en": "Trees", "purpose_en": "Test", "owner": "Team", "update_frequency": "Daily",
           "classification": "Public", "topic_category": "environment", "licence": "Open"}


def meaning(name, kind="String", others=()):
    return meanings.Table([name, *others]).meaning(name, kind)


@pytest.mark.parametrize("name,kind,text", [
    ("insp_date", "Date", "Date of the inspection"),
    ("applicant_last_name", "String", "Last name of the applicant"),
    ("contract_end_date", "Date", "End date of the contract"),
    ("BldgClass", "String", "Class of building"),
    ("segmentid", "Integer", "Identifier of the segment"),
    ("passenger_count", "Integer", "Number of passengers"),
    ("num_floors", "Integer", "Number of floors"),
    ("pct_vacant", "Double", "Percentage vacant"),
    ("price_avg", "Double", "Average price"),
    ("pop2020", "Integer", "Population, 2020"),
    ("has_pool", "String", "Whether it has pool"),
    ("fipscode", "String", "Federal FIPS code"),
    ("sensors_id", "Integer", "Identifier of the sensors"),
    ("insp_no", "String", "Inspection number"),
    ("length_ft", "Double", "Length in feet"),
    ("alt_name", "String", "Alternate name"),
    ("walls_energy_eff", "String", "Walls energy efficiency"),
    ("eff_date", "Date", "Effective date"),
    ("name_fr", "String", "Name in French"),
    ("tree_dbh", "Double", "Tree trunk diameter at breast height"),
])
def test_known_words_become_a_definition(name, kind, text):
    assert meaning(name, kind) == (text, "name rule")


@pytest.mark.parametrize("name,kind", [
    ("xq_date", "Date"), ("st_total", "Integer"), ("cd_total", "Integer"), ("dist_ref", "Integer"), ("vol_requests", "Integer"),
    ("smilesx", "String"), ("age_0_20_2014", "Double"), ("deaths_50_59_yrs", "Integer"), ("com_name", "String"),
    ("name_min", "String"), ("pct90", "Double"), ("percent_households_income_5", "Double"), ("2020", "Integer"), ("_", "String"), ("\u00e9tat", "String"),
])
def test_an_unknown_or_doubtful_part_leaves_the_meaning_empty(name, kind):
    assert meaning(name, kind) == ("", "")


@pytest.mark.parametrize("name,text", [("lastupdate", "Last update"), ("mail_zip_code", "Mail ZIP code"), ("status", "Status")])
def test_joined_words_are_separated(name, text):
    assert meaning(name) == (text, meanings.READABLE)


def test_a_plain_english_name_is_readable_but_not_explained():
    assert meaning("vehicle_color") == ("Vehicle color", meanings.READABLE)
    field = {"name": "vehicle_color", "alias": "vehicle_color", "type": "String"}
    layer = mdgen.suggest_fields([{"name": "Cars", "fields": [field]}])[0]
    assert mdgen.meaning_basis(ANSWERS, "Cars", field) == ("Vehicle color", "field name")
    assert not mdgen.missing_meanings(ANSWERS, [layer]) and mdgen.repeated_names(ANSWERS, [layer]) == ["Cars/vehicle_color"]


@pytest.mark.parametrize("columns,name,text", [
    (["nom_commune", "code_postal", "adresse"], "nom_commune", "Name of the commune"),
    (["nombre_lots", "nom_commune", "adresse", "annee"], "nombre_logements", "Number of dwellings"),
    (["nom_dep", "adresse", "nom_commune"], "nom_dep_min", ""),
    (["com_code", "libelle", "adresse", "annee"], "com_code", "Code for the commune"),
    (["nombre_municipio", "fecha", "direccion"], "nombre_municipio", "Name of the municipality"),
    (["municipio_nome", "sigla", "endereco"], "municipio_nome", "Name of the municipality"),
    (["comune", "provincia", "denominazione", "indirizzo"], "indirizzo", "Address"),
    (["gemeentenaam", "oppervlakte", "straat"], "oppervlakte", "Area"),
    (["hausnummer", "flaeche", "strasse"], "hausnummer", "House number"),
])
def test_names_in_other_languages(columns, name, text):
    found, basis = meanings.Table([*columns, name]).meaning(name, "String")
    assert found == text
    assert basis.startswith("translated from ") or not text


def test_one_foreign_word_does_not_decide_the_language():
    assert meanings.Table(["lot_dep", "block", "lot", "owner", "zoning"]).language == ""
    assert meaning("nombre", others=["block", "lot"]) == ("", "")


def test_a_standard_needs_several_of_its_names():
    assert meaning("stp", "Double") == ("", "")
    table = meanings.Table(["STP", "SLP", "DEWP", "WDSP", "MXSPD"])
    assert table.meaning("STP", "Double") == ("Mean station pressure for the day", "NOAA Global Summary of the Day")
    assert table.detail("STP") == ("hPa", "")
    assert meanings.Table(["start_date", "monday", "service_id"]).detail("start_date") == ("", "validityBegins")
    assert meanings.Table(["start_date"]).detail("start_date") == ("", "")


def test_name_id_is_indonesian_only_beside_other_languages():
    assert meaning("name_id")[0] == "Identifier of the name"
    assert meaning("name_id", others=["name_fr", "name_ja", "name_de"])[0] == "Name in Indonesian"


def test_a_doubtful_ending_does_not_become_a_language_or_a_key():
    names = ["name_id", "name_fr", "name_ja", "name_de"]
    found = mdgen.suggestion("name_id", "name_id", "String", table=meanings.Table(names))
    assert (found["meaning"], found["role"]) == ("Name in Indonesian", "")
    # AMERI_ES counts American Indian and Alaska Native people. It is not Spanish.
    assert mdgen.suggestion("AMERI_ES", "AMERI_ES", "Integer", table=meanings.Table(["AMERI_ES", "WHITE"])) is None
    assert meaning("gender_ar") == ("", "")
    assert meaning("gender_ar", others=["gender_en"]) == ("Gender in Arabic", "name rule")
    assert meaning("gender_en", others=["gender_ar"]) == ("Gender in English", "name rule")
    assert meaning("adm0_a3_ar", others=["adm0_a3"]) == ("", "")
    unknown = mdgen.suggestion("xq_id", "xq_id", "String", table=meanings.Table(["xq_id"]))
    assert (unknown["meaning"], unknown["role"]) == ("", "identifier")


def test_the_table_decides_between_two_readings():
    assert meaning("FCLASS", others=["ROUTE_ID", "AADT"]) == ("", "")
    assert meaning("fclass", others=["osm_id"])[0] == "OpenStreetMap feature class"
    assert [meaning(name, "Double")[0] for name in ("US_INVERT", "DS_ELEV", "us_state", "us_name", "pct_poc")] == [
        "Upstream invert", "Downstream elevation", "US state", "", "Percentage of people of color"]
    assert [meaning(name, "Double")[0] for name in ("school_dist", "DIST_SCHOOL", "DIST_FIRE", "capacity_mw", "MW_ID")] == [
        "School district", "", "", "Capacity in megawatts", ""]
    assert [meaning(name, "Double")[0] for name in ("price_per_sqft", "GIS_ACRES", "own_type", "TYPE_OWN", "ADDR1_ST", "NO_VEHICLES", "NO_GAS", "NO_LANES")] == [
        "Price per square foot", "Area in acres calculated in the GIS", "Type of owner", "Type own", "", "", "", "Number of lanes"]
    assert [meaning(name)[0] for name in ("NUM_BLDG", "num_status", "Number_of", "num_trees")] == ["", "", "", "Number of trees"]
    assert meaning("ACRES", "Double", ["ATTRIBUTE", "PARCEL_ID", "ZONING"])[0] == "Acres"
    assert meaning("ACRES", "Double", ["ATTRIBUTE", "WETLAND_TY"])[0] == "Area of the wetland"


def test_a_name_without_a_meaning_is_still_screened():
    field = {"name": "own_mgr", "alias": "own_mgr", "type": "String", "personal": False, "values": [["x", 1]]}
    mdgen.suggest_fields([{"name": "Sites", "fields": [field]}])
    assert field["personal"] and "values" not in field and "suggested" not in field


def test_a_superscript_digit_does_not_stop_the_run():
    assert meaning("name_type_\u00b2") == ("", "")


def test_short_clock_names_need_each_other():
    assert meaning("mo", "Integer") == ("", "")
    assert meaning("mo", "Integer", ["dy", "hr", "year"])[0] == "Month"


@pytest.mark.parametrize("name,personal", [
    ("own_nm", True), ("acct_num", True), ("addr1", True), ("user_type", False), ("bldg_name", False),
])
def test_full_words_are_screened_for_people(name, personal):
    field = {"name": name, "alias": name, "type": "String", "personal": False, "range": [1, 2], "values": [["x", 1]]}
    mdgen.suggest_fields([{"name": "Sites", "fields": [field]}])
    assert field["personal"] is personal
    # Nothing says that the other names are harmless, so their values stay out as well.
    assert "values" not in field and field.get("values_withheld", False) is not personal


@pytest.mark.parametrize("name", [
    "OWN_NAME", "OWNNAME1", "OWNERNME1", "OWNERNM2", "OWN1", "own_2", "ownfrst", "ownlast", "own_fname1", "owners", "WELL_OWN_NAME",
    "OWNADD1", "own_mailadd", "mail_add", "MAILING_AD", "mail1", "mail_street", "mail_name", "careofname", "care_of",
    "taxpayer", "taxpayer_name", "grantor", "co_grantee", "GRANTOR1", "GRANTEES", "TAXPAYERNME1", "MAILNME1", "OWN_STREET",
    "OWN_NM_FULL", "own_name_1", "own_mail_add_1", "care_of_name", "owners_en",
    "own_id", "own_zip", "own_city", "SITE_TELEP", "UNIT_LANDL", "CREATED_US", "LAST_EDITE", "lastupdateby",
    "BIRTHDAY", "birthdays", "child_birthday", "Birthday_1", "HOUSEHOLDER", "householder_name",
    "OWN1_NAME", "OWNFRSTNM", "IN_CARE_OF", "TAXPAYERADD1", "grantees_ar",
    "OWN_EN", "WELL_OWN_1", "INCAREOFNAME", "OWN_STREET_ADD1", "MAIL_TO_NAME", "OWNADDRLN1",
    "UNIT_OWN_ADD1", "UNIT_OWN_LAST", "HOUSE_OWN_FIRST", "HOME_OWN_STREET",
])
def test_short_owner_names_are_personal(name):
    assert mdgen.personal_name(name, meanings.Table([name]).spelled_out(name))


@pytest.mark.parametrize("name", [
    "ownership", "own_type", "ownedby", "owner_type", "owner_occ", "town_name", "down_name", "own_15", "number_of_owners",
    "home_ownership_rate", "mail_city", "mail_ballots", "domestic_mail_lbs", "grantee_type", "taxpayer_count", "OWN_NAME_CNT", "HH_OWN_1",
    "care_office", "child_care_offered", "care_officer_visits", "Crew that takes care of the tree", "Took care of maintenance",
    "own_1_vehicle", "own_2_vehicles", "mail_1_day", "Households that own 1 vehicle", "own_first_floor", "own_last_year",
    "own_add_date", "mail_add_date", "number_of_taxpayers", "num_grantees", "Amount awarded to grantees",
    "The town has its own name", "Distance to own street", "own" + "_en" * 3000,
])
def test_words_near_an_owner_stay_visible(name):
    assert not mdgen.personal_name(name, meanings.Table([name]).spelled_out(name))


def test_translated_owner_name_is_personal():
    fields = [{"name": n, "alias": n, "type": "String", "personal": False, "values": [["x", 1]]}
              for n in ("nom_proprietaire", "adresse_postale", "commune", "annee", "nom_commune")]
    mdgen.suggest_fields([{"name": "Lots", "fields": fields}])
    assert [f["name"] for f in fields if f["personal"]][:1] == ["nom_proprietaire"]
    assert not fields[-1]["personal"]


def test_alias_and_shared_meanings_come_first():
    table = meanings.Table(["insp_date"])
    assert mdgen.suggestion("insp_date", "Visit day", "Date", table=table)["meaning"] == "Visit day"
    assert mdgen.suggestion("insp_date", "Insp Date", "Date", table=table)["meaning"] == "Date of the inspection"
    shared = {"meaning_en": "Day of the site visit", "unit": "", "basis": "shared defaults"}
    assert mdgen.suggestion("insp_date", "Visit day", "Date", inherited=shared, table=table)["basis"] == "shared defaults"


def test_word_lists_are_consistent():
    assert not glossary.PLAIN & glossary.SHORT.keys()
    assert glossary.DETAILS.keys() <= glossary.STANDARDS.keys()
    texts = [*glossary.WHOLE.values(), *(t for s in glossary.STANDARDS.values() for t in s["fields"].values())]
    for text in texts:
        assert text and not mdgen.non_english_script(text) and not mdgen.looks_personal(text)
    for title, entry in glossary.STANDARDS.items():
        assert entry["needs"] >= 2, title
        units, roles = glossary.DETAILS.get(title, ({}, {}))
        assert units.keys() | roles.keys() <= entry["fields"].keys(), title


@pytest.mark.parametrize("name,text,basis,unit", [
    ("bldg_height_m", "Building height", "name rule", "m"), ("energy_kwh", "Energy", mdgen.meanings.READABLE, "kWh"),
    ("area_km2", "Area", mdgen.meanings.READABLE, "km\u00b2"), ("pop_km2", "", "", "people/km\u00b2")])
def test_a_unit_at_the_end_does_not_hide_the_meaning(name, text, basis, unit):
    hint = mdgen.suggestion(name, name, "Double", table=mdgen.meanings.Table([name]))
    assert (hint["meaning"], hint["basis"], hint["unit"]) == (text, basis, unit)


def test_a_standard_field_without_a_unit_is_documented():
    table = mdgen.meanings.Table(["stop_id", "stop_name", "stop_lat", "stop_lon", "wheelchair_boarding"])
    assert table.without_unit("WHEELCHAIR_BOARDING") and not table.without_unit("height")
    # Each feed chooses the unit of its distances, so only the author knows it.
    assert not table.without_unit("shape_dist_traveled")


def test_standard_coordinates_are_in_degrees():
    table = mdgen.meanings.Table(["ne_id", "adm0_a3", "sov_a3", "label_x", "label_y"])
    assert table.detail("LABEL_X")[0] == table.detail("label_y")[0] == "degrees"


@pytest.mark.parametrize("name,others,expected", [
    ("st_name", (), "Name of the street"), ("mobility_crudeprev", (), "Mobility crude prevalence"),
    ("gps_alt", (), "Gps altitude"), ("own_id", (), "Identifier of the owner"), ("num_sites", (), "Number of sites"),
    ("polyline_count", (), "Number of lines"), ("zip_l", ("zip_r",), "ZIP code on the left side"),
    ("DIABETES_CrudePrev", (), "Diabetes crude prevalence"),
])
def test_a_neighbour_settles_a_short_form(name, others, expected):
    assert meaning(name, others=list(others))[0] == expected


@pytest.mark.parametrize("name", [
    "st", "pct120059", "downid", "zip_l", "own_rent", "no_access", "per_soil", "st_no_to_left", "cnt2year", "totpop_fy"])
def test_a_doubtful_short_form_stays_empty(name):
    assert meaning(name) == ("", "")


def test_a_count_keeps_its_adjective_and_no_before_a_plural_is_a_number():
    assert meaning("CrashFatalCount", "Integer")[0] == "Number of fatal crashes"
    assert meaning("no_spans", "Integer")[0] == "Number of spans"
    assert meaning("no_spans", "String") == ("", "")


def test_a_long_label_takes_time_by_its_length():
    # Twice the length took four times as long, so these ran for minutes.
    started = time.perf_counter()
    for alias in ("ab12 " * 20000, "(" + " " * 20000 + "x"):
        for kind in ("String", "Double"):
            layer = {"name": "Sites", "fields": mdgen.profile([("a", alias, kind, {})], iter([(None,)]))}
            mdgen.suggest_fields([layer])
    assert time.perf_counter() - started < 10


def test_an_account_number_is_found_behind_many_codes():
    assert mdgen.contains_private_number("ab12 " * 500 + "GB82 WEST 1234 5698 7654 32")
    assert not mdgen.contains_private_number("ab12 " * 500 + "GB82 WEST 1234 5698 7654 33")


def test_the_number_of_an_earthquake_is_its_key():
    kinds = {"id": "String", "mag": "Double", "magtype": "String", "nst": "Integer", "rms": "Double"}
    def first(values, names=tuple(kinds)):
        layer = {"name": "Quakes", "fields": mdgen.profile([(name, "", kinds[name], {}) for name in names], iter([(value, 1.5, "md", 3, .1)[:len(names)] for value in values]))}
        mdgen.suggest_fields([layer])
        return layer["fields"][0]
    assert first(["pr2024001001", "pr2024001002"]).get("key")
    # A telephone number is still hidden, and so is such a code in any other table.
    assert first(["pr2024001001", "0501112223"])["personal"] and first(["pr2024001001", "pr2024001002"], ("id", "mag"))["personal"]
    # Another standard has other numbers, so the same shape there can be a telephone number.
    standard = glossary.KEYS["USGS National Map"][0]
    names = [standard, *(name for name in glossary.STANDARDS["USGS National Map"]["fields"] if name != standard)]
    fields = mdgen.profile([(name, "", "String", {}) for name in names], iter([("ab0501112223",) + (None,) * (len(names) - 1)]))
    assert meanings.Table(names).documented_key(standard) and fields[0]["personal"]
