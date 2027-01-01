# SPDX-License-Identifier: Apache-2.0
"""Meanings from the title, the other columns, ordinary words and the values. Every table here is invented."""
import pytest

from metadata_author import context, fieldrules, mdgen, meanings


def said(name, *others, title="", kind="String"):
    return context.Table([name, *others], title).meaning(name, kind)[0]


def described(names, rows, title="Zones", kind="String", alias=""):
    layer = {"name": title, "fields": mdgen.profile([(name, alias, kind, None) for name in names], rows)}
    mdgen.suggest_fields([layer])
    return layer["fields"]


@pytest.mark.parametrize("names, expected", [
    (("3_09_2015", "14_10_2015", "1_11_2015"), "Value on 3 September 2015"),
    (("09_03_2015", "10_14_2015", "11_01_2015"), "Value on 3 September 2015"),
    (("oct_17", "nov_17", "dec_2017"), "Value for October 2017"),
    (("2019", "2020", "2021"), "Value for 2019"),
    (("2019_20", "2020_21", "2021_22"), "Value for 2019-20"),
    (("jan_98", "feb_98", "mar_98"), "Value for January 1998"),
])
def test_a_series_of_columns_says_what_each_holds(names, expected):
    assert said(*names) == expected


@pytest.mark.parametrize("names", [
    ("3_09_2015", "4_10_2015", "1_11_2015"),  # The day and the month can both come first.
    ("3_09_2015", "14_10_2015"),
    ("oct_17", "nov_17"),
    ("2019", "2020"),
    ("10_14", "15_19", "20_24"),
    ("10_14", "15_19", "20_24", "building_age"),
    ("10_14", "age", "population"),
    ("1939", "1950", "1960", "1940_49"),
    ("jan_31", "feb_28", "mar_31"),
    ("jan_01", "feb_01", "mar_01"),
    ("jan_05", "feb_09", "mar_08"),
    ("jan_01", "jan_02", "jan_03", "jan_31"),
    ("67", "68", "69"),
])
def test_a_series_that_is_short_or_unclear_stays_empty(names):
    assert said(*names) == ""


def test_columns_named_after_ages():
    ages = [str(age) for age in range(30)]
    assert said("7", *ages, title="Population by age") == "Number of people aged 7"
    assert said("10_14", "15_19", "20_24", title="Population by age") == "Number of people aged 10 to 14"
    for title in ("Percentage of population by age", "Population by age (%)", "Buildings by age"):
        assert said("10_14", "15_19", "20_24", "residents", title=title) == ""
    assert said("7", *ages, title="Bus stops") == "" == said("7", *ages, title="Trees by age")


@pytest.mark.parametrize("name, title, expected", [
    ("status", "Traffic signals", "Status of the traffic signal"),
    ("Type", "Utilities\\Sewer_Valves", "Type of the sewer valve"),
    ("notes", "Tree records", "Notes about the tree"),
    ("name", "District boundary", "Name of the district"),
    ("capacity", "Parks 2024", "Capacity of the park"),
])
def test_the_title_says_what_a_general_field_describes(name, title, expected):
    assert context.Table([name], title).meaning(name, "String") == (expected, context.TITLE)


@pytest.mark.parametrize("title", [
    "", "Census 21 - Households", "Survey of parks", "Public Right of Way", "Trees and benches", "Zoning", "Layer 1",
    "ROW deeds", "Done locations", "Population estimates", "COVID cases", "Election results", "Driver locations", "Tenant boundaries",
    "Parks & Trails", "Schools, Libraries", "Roads/Bridges", "Rivers + Lakes", "Group\\Parks & Trails", "News", "Physics", "Qzx signals", "Parks | Trees"])
def test_an_unclear_title_adds_nothing(title):
    assert context.Table(["status"], title).meaning("status", "String") == ("Status", meanings.READABLE)


@pytest.mark.parametrize("name, title, expected", [
    ("pud_name", "Planned Unit Developments", "Planned unit development name"),
    ("pvmt_kind", "Pavement layers", "Pavement kind"),
    ("ddd_type", "Dogs", ""),
    ("appr_land", "Appraiser map", ""),
])
def test_a_short_form_needs_one_reading_in_the_title(name, title, expected):
    assert said(name, title=title) == expected


@pytest.mark.parametrize("name, expected", [
    ("lad23nm", "Local authority district name, 2023"),
    ("lad98cd", "Local authority district code, 1998"),
    ("LSOA11CD", "Lower super output area code, 2011"),
    ("wd22nmw", "Ward name in Welsh, 2022"),
    ("AWATER10", "Water area, 2010"),
    ("abc23nm", ""),
])
def test_official_names_with_a_year(name, expected):
    assert said(name) == expected


@pytest.mark.parametrize("name, expected", [
    ("cost_of_repairs_to_the_roof_per_year_since_2019", "Cost of repairs to the roof per year since 2019"),
    ("2023_2026_plan_budget", "2023-2026 plan budget"),
    ("rate_per_100_000_people", "Rate per 100,000 people"),
    ("no_of_wheelbarrows_repaired", "Number of wheelbarrows repaired"),
    ("no_of_lighthouses", "Number of lighthouses"),
    ("noofbridges", "Number of bridges"),
    ("dateofinspection", "Date of inspection"),
    ("numpassengers", "Number of passengers"),
    ("how_did_you_get_to_the_lighthouse", "How did you get to the lighthouse"),
    ("did_you_visit_the_park_in_qzavia_to_ride", "Did you visit the park in qzavia to ride"),
    ("lighthouse_open_y_n", "Lighthouse open (yes or no)"),
    ("eastings", "Eastings"),
])
def test_names_in_ordinary_words(name, expected):
    assert said(name) == expected


@pytest.mark.parametrize("name", [
    "lighthouse_qzx", "18_pop_2019", "Region_sup", "PrimaryCon", "imp_value", "A4_level", "earl_year", "9_lighthouses", "qz",
    "excl_wharf", "noparking_wharf", "noentry", "notrucks", "wharf_2010_11", "wharf_2010_11_05", "wharf_2019_20_05", "no_lifts", "no_wheelbarrows", "ind", "of_connections_with_heatpumps", "deprived_20_of_the_homes", "did_you_visit_qzavia_in_the_ozavic_park_today", "lighthouse_x"])
def test_an_unclear_part_leaves_the_name_empty(name):
    assert said(name) == ""


def test_pollutants_need_a_table_about_the_air():
    air = ("pm25", "no2", "co")
    assert context.Table(air).meaning("co", "String") == ("", "") == context.Table([*air, "state"]).meaning("co", "Double")
    assert said("co", *air, kind="Double") == "CO (carbon monoxide)"
    assert said("no2", *air, kind="Double") == "NO2 (nitrogen dioxide)"
    assert said("co_ppm", *air, kind="Double") == "CO parts per million"
    assert said("co_name", *air, kind="Double") == "" and said("parcel_no2", *air) == "Parcel no 2"
    assert said("o3") == "O3 (ozone)"
    assert said("co", "name") == ""
    assert said("parcel_no2", "name") == "Parcel no 2"


@pytest.mark.parametrize("title, names", [
    ("Water quality", ("ph", "no3", "nh3", "po4")), ("Groundwater wells", ("no3", "nh3", "cl")), ("River samples", ("no3", "nh3")),
    ("Samples", ("no3", "co2", "alkalinity")), ("Samples", ("nh3", "ch4"))])
def test_nitrite_in_water_is_no_gas(title, names):
    assert said("no2", *names, title=title, kind="Double") == ""
    assert "dioxide" not in said("avg_no2", *names, title=title, kind="Double")


def test_long_beside_lat_is_the_longitude():
    assert said("long", "lat") == "Longitude of the location"
    assert said("long") == "Long"


def test_hours_and_channels_are_no_pollutants():
    assert said("pm10", "am8", "am10", "pm2", "pm4", title="Traffic counts", kind="Integer") == ""
    hours = [f"{half}{hour}" for half in ("am", "pm") for hour in range(1, 13)]
    assert said("pm10", *hours, kind="Integer") == "" == said("pm1", *hours, kind="Integer")
    assert said("ch4", "ch1", "ch2", "ch3", kind="Double") == ""
    assert said("pm2_5", "pm10", kind="Double") == "PM2.5 (particles up to 2.5 micrometres)"


def test_an_industrial_number_is_no_indicator():
    assert said("jobs_ind", kind="Integer") == ""
    assert said("wharf_ind") == "Wharf indicator"


@pytest.mark.parametrize("names", [("strt_kind", "structure_type"), ("prmt_kind", "permanent", "permit"), ("trct_kind", "traction"),
                                   ("ptrl_kind", "patrol_area", "petrol_type"), ("cntl_kind", "centerline_type")])
def test_a_short_form_is_not_explained_by_an_unrelated_column(names):
    assert said(*names) in ("", "Tract kind")


def test_drainage_codes():
    assert said("sl", title="Sewer lines") == "Surface level"
    assert said("sl_no", title="Sewer lines") == "" == said("gl_code", title="Sewer lines")
    assert said("status", title="Schools near parks") == "Status of the school"


def test_a_foreign_table_is_not_read_as_english():
    names = ["nom_commune", "code_postal", "adresse", "voie", "numero", "chat"]
    table = context.Table(names, "Communes")
    assert table.language and table.meaning("chat", "String") == ("", "")


def test_a_refusal_of_the_name_rules_stands():
    assert meanings.Table(["min_date"]).meaning("min_date", "String") == ("", "") == context.Table(["min_date"]).meaning("min_date", "String")


def test_yes_or_no_values():
    field, other = described(["dishwasher", "side"], [("Yes", "N"), ("No", "N")])
    assert field["suggested"]["meaning"] == "Dishwasher (yes or no)" and field["suggested"]["basis"] == context.VALUES
    assert "yes or no" not in other["suggested"]["meaning"]


def test_no_alone_can_be_norway():
    field, = described(["country"], [("NO",), ("no",)])
    assert "yes or no" not in field["suggested"]["meaning"]


def test_a_year_and_an_age_are_no_period():
    for name in ("pop_2020_65_plus", "pop_2010_18_64", "hh_2010_35_44"):
        assert "-" not in said(name, kind="Integer")
    assert said("sales_forecast_2019_20") == "Sales forecast 2019-20"


def test_the_two_sides_of_a_road_keep_their_names():
    assert said("name_l", "name_r", title="Road segments") == "Name on the left side"


def test_the_words_of_a_title_do_not_make_an_amount_a_code():
    layer = {"name": "Income by postal code", "fields": mdgen.profile([("value", "", "Double", None)], [(n % 200 + 1000.5,) for n in range(300)])}
    mdgen.suggest_fields([layer])
    assert not mdgen._is_label(layer["fields"][0])


def test_the_unit_is_not_repeated():
    assert fieldrules.suggest("weight_kg", "", "Double", names={"weight_kg"}, table=context.Table(["weight_kg"]))["meaning"] == "Weight"


def test_web_links_are_recognized_and_never_written():
    rows = [(f"https://example.org/item/{i}", f"https://example.org/{i}" if i % 2 else "none") for i in range(40)]
    link, mixed = described(["brochure_url", "remark"], rows)
    assert link["suggested"]["meaning"] == "Web link: brochure"
    assert "link" not in (mixed.get("suggested") or {}).get("meaning", "").casefold()
    assert "example.org" not in repr(link["suggested"]) and not any(key.startswith("_") for key in [*link, *mixed])


def test_a_link_keeps_the_words_of_the_better_meaning():
    fields = described(["instagram_url", "GIS_url"], [("https://example.org/a", "https://example.org/b")])
    assert [field["suggested"]["meaning"] for field in fields] == ["Link to the Instagram page", "Web link: GIS"]


@pytest.mark.parametrize("title", ["\u0627\u0644\u0623\u0645\u0637\u0627\u0631", "someone@example.org"])
def test_a_title_that_cannot_be_shown_costs_no_unit(title):
    layer = {"name": title, "fields": mdgen.profile([("value", "", "Double", None)], [(1.5,), (2.5,)])}
    mdgen.suggest_fields([layer], {"value": {"unit": "mm"}})
    assert layer["fields"][0]["suggested"]["unit"] == "mm" and layer["fields"][0]["suggested"]["meaning"] == "Value"


def test_a_value_in_a_layer_of_things_is_no_measure():
    assert said("value", title="Parcels", kind="Double") == "Value"
    assert said("value", title="Rainfall", kind="Double") == "Value of the measure in this table: Rainfall"
    assert said("value", title="Land cover", kind="Integer") == "Value"
    assert said("depth_mw", title="Wells", kind="Double") == said("well_mw", title="Wells", kind="Double") == ""


@pytest.mark.parametrize("title, personal", [
    ("Employee", True), ("People", True), ("Staff 2024", True), ("Volunteers and staff", True), ("Members of the club", True),
    ("Patients list", True), ("Team\\Council employees", True), ("Owner parcels", False), ("Building inspectors", True), ("Voter roster", True), ("Residents by ward", False), ("Residents (by ward)", False), ("People in poverty by county", False),
    ("Volunteers\\Bridges", False), ("\u0645\u062c\\Employees", True), ("Employees \u0645\u062c", True), ("Clinics by patient", False),
    ("Facilities for people with disabilities", False), ("Housing for staff", False), ("Council member areas", False), ("Public art - Artists", True), ("Student housing", False), ("Peoples Park", False)])
def test_layers_of_people(title, personal):
    field, = described(["name"], [("Invented",)], title=title)
    assert field["personal"] is personal


def test_only_the_names_of_people_are_hidden_in_a_layer_of_people():
    arabic = "\u0627\u0644\u0627\u0633\u0645"
    names = ["nm", "NAME_1", "first_name", arabic, "badge_photo", "street_name", "dept_name"]
    fields = described(names, [("Invented",) * len(names)], title="Staff")
    assert [field["personal"] for field in fields] == [True, True, True, True, True, False, False]
    assert described(["fld_1"], [("Invented",)], title="Staff", alias="Name")[0]["personal"]


def test_an_alias_of_the_owner_wins_over_the_values():
    field, = described(["brochure_url"], [("https://example.org/a",)], alias="Leaflet for visitors")
    assert field["suggested"]["meaning"] == "Leaflet for visitors"


def test_a_personal_field_gets_nothing_from_its_values():
    field, = described(["owner_name"], [("Yes",), ("No",)])
    assert field["personal"] and "yes or no" not in repr(field)


@pytest.mark.parametrize("name", ["name", "photo", "image", "portrait", "biography"])
def test_a_table_of_people_hides_names_and_pictures(name):
    field, = described([name], [("Invented",)], title="Volunteers")
    assert field["personal"] and "values" not in field and "distinct" not in field
    assert "link" not in described([name], [("https://example.org/a",)], title="Volunteers")[0]["suggested"]["meaning"]
    assert not described([name], [("Invented",)], title="Bridges")[0]["personal"]


def test_a_name_that_only_the_word_list_explains_is_still_screened():
    field, = described(["patientsurname"], [("Invented",)])
    assert field["personal"] and "values" not in field


def test_an_arabic_alias_wins_over_a_word_found_by_chance():
    alias = "\u0627\u0633\u0645 \u0627\u0644\u062d\u064a"
    for name in ("hay", "Field1"):
        found = fieldrules.suggest(name, alias, "String", names={name.casefold()}, table=context.Table([name]))
        assert found["basis"] == meanings.ARABIC and found["meaning"] == "Name of the neighborhood"


def test_a_distance_to_a_school_is_no_district():
    for name in ("school_dist_m", "school_dist_ft"):
        assert "istrict" not in fieldrules.suggest(name, "", "Double", names={name}, table=context.Table([name]))["meaning"]
    assert said("school_dist") == "School district"


@pytest.mark.parametrize("names", [[], ["_"], [""], ["\u0627\u0633\u0645"], ["99999999999"], ["31_31_2015", "32_13_2015", "1_1_2015"]])
def test_odd_names_do_not_fail(names):
    table = context.Table(names, "\\ - | (")
    for name in names:
        assert isinstance(table.meaning(name, "String")[0], str) and isinstance(table.spelled_out(name), str)


@pytest.mark.parametrize("name, expected", [
    ("near_dist_m", "Distance to the nearest feature"), ("near_dist_km", "Distance to the nearest feature"), ("buff_dist_m", "Buffer distance")])
def test_a_known_distance_keeps_its_meaning_beside_a_unit(name, expected):
    field, = described([name], [(12.5,)], title="Hydrants", kind="Double")
    assert field["suggested"]["meaning"] == expected and field["suggested"]["unit"] == name.rsplit("_", 1)[1]


@pytest.mark.parametrize("meaning, expected", [
    ("Link of the image", "Web link: image"), ("URL of the website", "Web link"), ("Website for booking", "Web link: booking")])
def test_a_link_text_starts_with_its_subject(meaning, expected):
    assert context.from_values(meaning, (), True) == expected


@pytest.mark.parametrize("title, name", [
    ("Mile Markers", "measure"), ("Parcels by ward", "value"), ("Parcels & Buildings", "value"), ("Weather Stations", "obs")])
def test_a_table_of_things_has_no_single_measure(title, name):
    assert "this table" not in said(name, title=title, kind="Double")


def test_a_measure_by_place_keeps_its_text():
    for title in ("Air quality by stations", "Crime rates by districts"):
        assert said("obs_value", title=title, kind="Double") == f"Value of the measure in this table: {title}"


def test_small_faults_of_the_last_review():
    ages = ("10_14", "15_19", "20_24", "25_29")
    assert said(*ages, title="Population by age", kind="Integer") == "Number of people aged 10 to 14"
    assert said(*ages, title="Female population by age", kind="Integer") == "" == said(*ages, title="Population change by age", kind="Integer")
    assert said("name", title="United States") == "Name" == said("name", title="Wales")
    assert said("nounits", kind="Integer") == "" == said("notrains", kind="Integer")


@pytest.mark.parametrize("name,expected", [
    ("med_household_inc", "Median household income"),
    ("household_inc", "Household income"),
    ("voltage_kv", "Voltage (kV)"),
    ("sub_category", "Subcategory"),
    ("county_zip_codes", "County ZIP code"),
])
def test_short_forms_beside_the_words_that_settle_them(name, expected):
    table = context.Table([name])
    assert table.meaning(name, "Double")[0] == expected


def test_income_is_not_read_into_every_inc():
    assert context.Table(["total_inc"]).meaning("total_inc", "Double")[0] == ""


@pytest.mark.parametrize("names,data_type,expected", [
    (["zone_a", "zone_b", "zone_c", "zone_d", "zone_e"], "String", ""),
    (["name_a", "name_e"], "String", "Name in Arabic"),
    (["area_comme"], "String", ""),
    (["flow_contr"], "String", ""),
    (["percent_na"], "Double", ""),
    (["pm25_avg", "pm25_max", "pm10_avg", "pm10_max"], "Double", "PM2.5 average"),
    (["STNAME", "STATE", "COUNTY", "CTYNAME"], "String", ""),
    (["NHS", "CLINIC"], "String", ""),
])
def test_short_names_with_more_than_one_reading(names, data_type, expected):
    assert context.Table(names).meaning(names[0], data_type)[0] == expected


def test_a_standard_leaves_the_unit_open_where_it_differs():
    names = ["near_angle", "near_dist", "near_fc", "near_fid", "near_rank", "near_x", "near_y"]
    assert not context.Table(names).without_unit("near_dist")


@pytest.mark.parametrize("title,expected", [
    ("Population by age group", "Number of people aged 5 to 9"),
    ("Cancer deaths by age", ""),
    ("Female population by age", ""),
    ("Households by age of head", ""),
    ("Percent of population by age", ""),
])
def test_an_age_table_counts_people_only_when_the_title_agrees(title, expected):
    assert context.Table(["age_0_4", "age_5_9", "age_10_14", "population"], title=title).meaning("age_5_9", "Double")[0] == expected


@pytest.mark.parametrize("names,expected", [
    (["SITE_MANAG"], ""),
    (["CITY_COMMI"], ""),
    (["GAS_DISTRI"], ""),
    (["GAS_PRODUC"], ""),
    (["END_CONTRA"], ""),
    (["wing_a", "wing_e"], ""),
    (["government_agency_ar", "government_agency_en"], "Government agency in Arabic"),
    (["gov_name_ar", "gov_name_en"], "Name of the governorate in Arabic"),
    (["fy20_budget", "fy21_budget", "fy22_budget"], "Fiscal year 2020 budget"),
])
def test_faults_of_the_second_review_of_aliases(names, expected):
    assert context.Table(names).meaning(names[0], "String")[0] == expected


def test_a_length_from_a_survey_keeps_its_unit_row():
    assert not context.Table(["gps_date", "gps_time", "gps_length", "gps_area"]).without_unit("gps_length")
