# SPDX-License-Identifier: Apache-2.0
"""Arabic names are written as escapes, because repository files hold Latin letters only."""
import time

import pytest

from metadata_author import arabic, context, fieldrules, mdgen, meanings


def meaning(name, others=()):
    return meanings.Table([name, *others]).meaning(name, "String")


@pytest.mark.parametrize("name,expected", [
    ("\u0631\u0642\u0645_\u0627\u0644\u0642\u0637\u0639\u0629", "Parcel number"),
    ("\u0627\u0633\u0645_\u0627\u0644\u062d\u064a", "Name of the neighborhood"),
    ("\u0639\u062f\u062f_\u0627\u0644\u0637\u0644\u0627\u0628", "Number of students"),
    ("\u0627\u0644\u0645\u0633\u0627\u062d\u0629_\u0627\u0644\u0643\u0644\u064a\u0629_\u0644\u0644\u0623\u0631\u0636", "Total area for the land"),
    ("\u0639\u062f\u062f_\u0623\u0637\u0628\u0627\u0621_\u0630\u0643\u0648\u0631", "Number of male doctors"),
    ("\u0633\u0643\u0627\u0646_2010", "Population, 2010"),
    ("\u0627\u0633\u0645_\u0627\u0644\u0634\u0627\u0631\u0639_\u0639\u0631\u0628\u064a", "Name of the street in Arabic"),
    ("\u0639\u0645\u0642_\u0627\u0644\u062d\u0641\u0631_\u0645", "Depth of excavation"),
    ("\u0634\u0631\u0643\u0629_\u0627\u0644\u062a\u0623\u0645\u064a\u0646", "Insurance company"),
    ("\u0627\u0644\u062c\u0647\u0629_\u0627\u0644\u0645\u0627\u0644\u0643\u0629", "Owning agency"),
    ("\u0647\u0644 \u064a\u0648\u062c\u062f \u0645\u0635\u0639\u062f", "Whether there is an elevator"),
    ("\u0645\u0633\u062c\u062f/\u0645\u062f\u0631\u0633\u0629", "Mosque or school"),
    ("\u062e\u0637_\u0627\u0644\u0637\u0648\u0644", "Longitude"),
    ("\u0646\u0648\u0639_\u0627\u0644\u0645\u0628\u0646\u064a", "Type of the building"),
    ("\u0646\u0648\u0639_\u0627\u0644\u0645\u0628\u0646\u0649", "Type of the building"),
    ("\u0633\u0643\u0627\u06462010", "Population, 2010"),
    ("\u0639\u062f\u062f_\u0627\u0644\u0633\u0643\u0627\u0646_\u0639\u0627\u0645_2020", "Population, 2020"),
    ("\u0627\u0644\u0637\u0631\u064a\u0642_\u0627\u0644\u0639\u0627\u0645", "Public road"),
    ("\u0627\u0644\u0645\u062f\u064a\u0631_\u0627\u0644\u0639\u0627\u0645", "General manager"),
    ("\u0627\u0644\u062d\u062f_\u0627\u0644\u0623\u0642\u0635\u0649_\u0644\u0644\u0633\u0631\u0639\u0629", "Upper limit for the speed"),
    ("\u062d\u062f_\u0627\u0644\u0633\u0631\u0639\u0629", "Speed limit"),
    ("\u0627\u0644\u062d\u062f_\u0627\u0644\u0634\u0645\u0627\u0644\u064a", "Northern boundary"),
    ("\u0627\u0644\u0627\u0631\u062a\u0641\u0627\u0639_\u0639\u0646_\u0633\u0637\u062d_\u0627\u0644\u0628\u062d\u0631", "Elevation above sea level"),
    ("\u0631\u0642\u0645_\u0627\u0644\u062d\u0633\u0627\u0628", "Account number"),
    ("\u0627\u0644\u0631\u0645\u0632_\u0627\u0644\u0628\u0631\u064a\u062f\u064a", "Postal code"),
    ("\u0625\u0634\u0627\u0631\u0629_\u0627\u0644\u0645\u0631\u0648\u0631", "Traffic signal"),
    ("\u0642\u0648\u0629_\u0627\u0644\u0639\u0645\u0644", "Labor force"),
    ("\u0627\u0644\u0645\u0633\u0627\u062d\u0629_\u0628\u0627\u0644\u0645\u062a\u0631_\u06452", "Area in square meters"),
    ("\u0627\u0644\u0637\u0648\u0644 \u0628\u0627\u0644\u0645\u062a\u0631 (\u0645)", "Length in meters"),
    ("\u0627\u0644\u0645\u0633\u0627\u062d\u0629 \u0628\u0627\u0644\u0645\u062a\u0631 \u0627\u0644\u0645\u0631\u0628\u0639 \u06452", "Area in square meters"),
    ("\u0627\u0644\u0646\u0633\u0628\u0629_\u0627\u0644\u0645\u0626\u0648\u064a\u0629", "Percentage"),
    ("\u062f\u0631\u062c\u0629_\u0645\u0626\u0648\u064a\u0629", "Degrees Celsius"),
    ("\u0627\u0644\u0645\u062c\u0645\u0648\u0639_\u0627\u0644\u0643\u0644\u064a", "Overall total"),
    ("\u0627\u0644\u0633\u0639\u0631 \u0628\u0627\u0644\u0645\u062a\u0631 \u0627\u0644\u0645\u0631\u0628\u0639", "Price per square meter"),
    ("\u0627\u0644\u0633\u0639\u0631 \u0628\u0627\u0644\u0645\u062a\u0631 (\u06452)", "Price per square meter"),
    ("\u0627\u0644\u0643\u062b\u0627\u0641\u0629 \u0628\u0627\u0644\u0647\u0643\u062a\u0627\u0631", "Density per hectare"),
    ("\u0627\u0644\u0633\u0639\u0631 \u0628\u0627\u0644\u0631\u064a\u0627\u0644", "Price in riyals"),
    ("\u0627\u0644\u0645\u0633\u0627\u062d\u0629 \u0628\u0627\u0644\u0647\u0643\u062a\u0627\u0631", "Area in hectares"),
    ("\u0627\u0633\u0645_\u0627\u0644\u0633\u0646\u0629_\u0639\u0631\u0628\u064a", "Name of the year in Arabic"),
    ("\u0633\u0643\u0627\u0646_\u0642\u0637\u0631", "Population of Qatar"),
    ("\u0642\u064a\u0645\u0629 \u0627\u0644\u0627\u0631\u062a\u0641\u0627\u0639 \u0628\u0627\u0644\u0645\u062a\u0631", "Value of the height in meters"),
    ("\u0645\u0639\u062f\u0644 \u0627\u0644\u0627\u0633\u062a\u0647\u0644\u0627\u0643 \u0628\u0627\u0644\u0645\u062a\u0631 \u0627\u0644\u0645\u0643\u0639\u0628", "Rate of consumption in cubic meters"),
    ("\u0645\u062d\u0637\u0629_\u0627\u0644\u0637\u0627\u0642\u0629", "Power station"),
    ("\u0645\u0635\u062f\u0631_\u0627\u0644\u0637\u0627\u0642\u0629", "Source of energy"),
    ("\u0634\u0628\u0643\u0629_\u0627\u0644\u0635\u0631\u0641_\u0627\u0644\u0635\u062d\u064a", "Sewerage network"),
    ("\u0645\u0627\u0621___\u0643\u0647\u0631\u0628\u0627\u0621", "Water or electricity"),
])
def test_known_words_become_an_english_meaning(name, expected):
    assert meaning(name) == (expected, "translated from Arabic")


@pytest.mark.parametrize("name", [
    "\u0631\u0642\u0645_\u0642\u0644\u0645\u0648\u0646",  # one unknown word
    "\u0642\u064a\u0645\u0629_\u0622\u062e\u0631_\u0627\u0644\u0642\u0631\u0636",  # last or other
    "\u0633\u0643\u0646\u064a",  # an adjective alone
    "\u0639\u062f\u062f_21",  # a count of nothing
    "\u0645\u064a\u0632\u0627\u0646\u064a\u0629_\u0639\u0627\u0645",  # the budget of the year or the general budget
    "\u062d\u062f_\u0627\u0644\u0627\u0631\u062a\u0641\u0627\u0639",  # a limit and no boundary
    "\u0627\u0644\u0633\u0639\u0631 \u0631\u064a\u0627\u0644 \u06452",  # a price for each square meter
    "\u0627\u0631\u062a\u0641\u0627\u0639 dm",  # a Latin unit that is no Arabic word
    "\u0639\u062f\u062f_\u0627\u0644\u0637\u0644\u0627\u0628_\u0633\u0646\u0629_2",  # a year of two digits or something else
    "\u0642\u064a\u0645\u0629 \u0627\u0644\u0623\u0631\u0636 \u0628\u0627\u0644\u0645\u062a\u0631 \u0627\u0644\u0645\u0631\u0628\u0639",  # a value in meters or for each of them
    "\u0637\u0627\u0642\u0629_\u0627\u0644\u0645\u062f\u0631\u0633\u0629",  # the energy or the capacity
    "\u0627\u0644\u0645\u0633\u0627\u062d\u0629 \u0647\u0643\u062a\u0627\u0631 \u0643\u06452",  # two units that disagree
])
def test_a_doubtful_arabic_name_stays_empty(name):
    assert meaning(name) == ("", "")


def test_a_cut_shapefile_name_is_completed_only_when_one_word_fits():
    assert meaning("\u0627\u0644\u0645\u0646\u0637")[0] == "Region"
    assert meaning("\u0627\u0644\u0639\u0645\u0644") == ("", "")


def test_an_arabic_alias_explains_a_latin_name():
    alias = "\u0627\u0633\u0645 \u0627\u0644\u062d\u064a"
    table = meanings.Table(["fld_9"])
    found = mdgen.suggestion("fld_9", alias, "String", table=table)
    assert (found["meaning"], found["basis"]) == ("Name of the neighborhood", "translated from Arabic")


@pytest.mark.parametrize("name,personal", [
    ("\u0631\u0642\u0645_\u0627\u0644\u0645\u0648\u0628\u0627\u064a\u0644", True),
    ("\u0627\u0633\u0645_\u0627\u0644\u0645\u0627\u0644\u0643", True),
    ("\u0645\u0648\u0638\u0641", True),
    ("\u0627\u0644\u0628\u0631\u064a\u062f_\u0627\u0644\u0625\u0644\u0643\u062a\u0631\u0648\u0646\u064a_\u0644\u0644\u0645\u0633\u062a\u062b\u0645\u0631", True),
    ("\u0646\u0648\u0639_\u0627\u0644\u0645\u0628\u0646\u0649", False),
    ("\u0627\u0633\u0645_\u0627\u0644\u0634\u0627\u0631\u0639", False),
    ("\u0645\u0648\u0638\u06412", True),
    ("\u0645\u0627\u0644\u06433", True),
    ("\u0631\u0628_\u0627\u0644\u0623\u0633\u0631\u0629", True),
])
def test_the_english_reading_is_screened_for_people(name, personal):
    assert mdgen.personal_name(name, meanings.Table([name]).spelled_out(name)) is personal


@pytest.mark.parametrize("alias", [
    "\u0645\u0627\u0644\u0643",
    "\u0645\u0648\u0638\u0641",
    "\u0627\u0633\u0645 \u0627\u0644\u0645\u062f\u064a\u0631",
    "\u0627\u0633\u0645 \u0627\u0644\u0633\u0627\u0626\u0642",
    "\u0627\u0633\u0645 \u0627\u0644\u0645\u062a\u0648\u0641\u0649",
    "\u0627\u0633\u0645 \u0627\u0644\u0633\u0627\u0626\u0642 \u0648\u0646\u0648\u0639 \u0627\u0644\u0645\u0631\u0643\u0628\u0629",  # the driver and the type of the vehicle
    "\u0639\u062f\u062f \u0627\u0644\u0637\u0644\u0627\u0628 \u0648\u0627\u0633\u0645 \u0627\u0644\u0645\u062f\u064a\u0631",  # the number of students and the name of the manager
    "\u0627\u0633\u0645 \u0627\u0644\u0633\u0627\u0626\u0642 *",
])
def test_an_arabic_alias_is_screened_for_people(alias):
    field = {"name": "F1", "alias": alias, "type": "String", "personal": False, "values": [["x", 1]]}
    mdgen.suggest_fields([{"name": "Sites", "fields": [field]}])
    assert field["personal"] and "values" not in field


def test_short_arabic_names_in_a_shapefile_are_screened_as_they_are_read():
    table = meanings.Table(["\u0645\u0627\u0644\u0643", "\u0646\u0648\u0639"])
    assert table.meaning("\u0645\u0627\u0644\u0643", "String")[0] == "Owner"
    assert mdgen.suggests_person("\u0645\u0627\u0644\u0643", "", {}, table)


def test_length_and_width_as_aliases_of_a_coordinate():
    for name, alias, expected in (("lon", "\u0627\u0644\u0637\u0648\u0644", "Longitude of the location"), ("lat", "\u0627\u0644\u0639\u0631\u0636", "Latitude of the location"),
                                  ("POINT_X", "\u0627\u0644\u0637\u0648\u0644", "X coordinate of the location"),
                                  ("BLDG_NAME", "\u0627\u0644\u0627\u0633\u0645", "Name of the building"),
                                  ("PARCEL_ID", "\u0627\u0644\u0631\u0642\u0645", "Identifier of the parcel"),
                                  ("fld_1", "\u0627\u0644\u0637\u0648\u0644", "Length")):
        assert mdgen.suggestion(name, alias, "Double", table=meanings.Table(["lon", "lat", "POINT_X", "POINT_Y", "fld_1"]))["meaning"] == expected


@pytest.mark.parametrize("name,alias,expected", [
    ("CITY_CODE", "\u0627\u0644\u0645\u062f\u064a\u0646\u0629", "Code for the city"),
    ("POP_2020", "\u0639\u062f\u062f \u0627\u0644\u0633\u0643\u0627\u0646", "Population, 2020"),
    ("YEAR_BUILT", "\u0627\u0644\u0633\u0646\u0629", "Year built"),
    ("STREET_NAME", "\u0627\u0644\u0634\u0627\u0631\u0639", "Name of the street"),
    ("Shape__Area", "\u0627\u0644\u0645\u0633\u0627\u062d\u0629", "Area of the shape, calculated by ArcGIS"),
    ("PARCEL_AREA", "\u0627\u0644\u0645\u0633\u0627\u062d\u0629", "Parcel area"),
    ("created_date", "\u062a\u0627\u0631\u064a\u062e \u0627\u0644\u0625\u0646\u0634\u0627\u0621", "Date created"),
    ("WEBSITE", "\u0627\u0644\u0645\u0648\u0642\u0639", "Web link"),
    ("ELEVATION", "\u0627\u0644\u0627\u0631\u062a\u0641\u0627\u0639", "Elevation"),
    ("CAPACITY", "\u0627\u0644\u0637\u0627\u0642\u0629", "Capacity"),
    ("NAME_1", "\u0627\u0633\u0645 \u0627\u0644\u0634\u0627\u0631\u0639", "Name of the street"),
    ("ID", "\u0631\u0642\u0645 \u0627\u0644\u0642\u0637\u0639\u0629", "Parcel number"),
    ("LENGTH", "\u0637\u0648\u0644 \u0627\u0644\u0637\u0631\u064a\u0642", "Length of the road"),
    ("NO", "\u0631\u0642\u0645 \u0627\u0644\u0645\u0628\u0646\u0649", "Building number"),
    ("FLD_3", "\u0627\u0644\u062d\u064a", "Neighborhood"),
    ("NAME", "\u0627\u0644\u0627\u0633\u0645", "Name"),
])
def test_an_arabic_alias_counts_only_when_it_says_more_than_the_name(name, alias, expected):
    assert mdgen.suggestion(name, alias, "Double", table=meanings.Table([name]))["meaning"] == expected


@pytest.mark.parametrize("name,unit", [
    ("\u0627\u0644\u0645\u0633\u0627\u062d\u0629_\u0643\u06452", "km²"),
    ("\u0645\u0633\u0627\u062d\u0629_\u0627\u0644\u0623\u0631\u0636_\u06452", "m²"),
    ("\u0633\u0639\u0631_\u06452", ""),
    ("\u0627\u0644\u0643\u062b\u0627\u0641\u0629_\u0643\u06452", ""),
    ("\u0627\u0644\u0633\u0643\u0627\u0646_\u0643\u06452", ""),
    ("\u0633\u0639\u0631_\u0627\u0644\u0645\u0633\u0627\u062d\u0629_\u06452", ""),
])
def test_an_arabic_square_unit_needs_an_area(name, unit):
    assert fieldrules.unit_of(name, "", "Double") == unit
    words, _, symbol = name.rpartition("_")
    assert fieldrules.unit_of("F1", f"{words.replace('_', ' ')} ({symbol})", "Double") == unit


def test_every_letter_reads_and_every_list_is_consistent():
    assert len(arabic._LETTERS) == 31
    assert not set(arabic.NOUNS) & set(arabic.PLURALS)
    assert not arabic.is_arabic("PARCEL_ID")
    assert all(" ".join(map(arabic._bare, phrase.split())) == phrase for phrase in arabic.PHRASES)


def test_a_unit_in_brackets_never_hides_the_unit_of_the_name():
    assert fieldrules.unit_of("AREA_M2", "\u0642\u0637\u0639\u0629 \u0627\u0644\u0623\u0631\u0636 (m\u00b2)", "Double") == "m\u00b2"
    assert fieldrules.unit_of("F1", "\u0645\u0633\u0627\u062d\u0629 \u0627\u0644\u0625\u0633\u0643\u0627\u0646 (m\u00b2)", "Double") == "m\u00b2"
    assert fieldrules.unit_of("LAND_AREA", "\u0627\u0644\u0627\u0631\u0636 (ha)", "Double") == "ha"


@pytest.mark.parametrize("name,alias,expected", [
    ("PROJ_STATUS", "\u062d\u0627\u0644\u0629 \u0627\u0644\u0645\u0634\u0631\u0648\u0639", "Status of the project"),
    ("DATE_OF_EN", "\u062a\u0627\u0631\u064a\u062e \u0646\u0647\u0627\u064a\u0629 \u0627\u0644\u0645\u0634\u0631\u0648\u0639", "End date of the project"),
    ("HOSP_NAME_EN", "\u0627\u0633\u0645 \u0627\u0644\u0645\u0633\u062a\u0634\u0641\u0649", "Name of the hospital in English"),
    ("ENNAME", "\u0627\u0633\u0645 \u0627\u0644\u0645\u0628\u0646\u0649 \u0628\u0627\u0644\u0644\u063a\u0629 \u0627\u0644\u0627\u0646\u0643\u0644\u064a\u0632\u064a\u0629", "Name of the building in English"),
    ("LOAN_VALUE", "\u0642\u064a\u0645\u0629 \u0622\u062e\u0631 \u0642\u0631\u0636", "Value of the last loan"),
    ("SCHOOL_CNT", "\u0639\u062f\u062f \u0627\u0644\u0645\u062f\u0627\u0631\u0633 \u0627\u0644\u0627\u0628\u062a\u062f\u0627\u0626\u064a\u0629", "Number of primary schools"),
    ("ROAD_W", "\u0639\u0631\u0636 \u0627\u0644\u0634\u0627\u0631\u0639 \u0628\u0627\u0644\u0645\u062a\u0631", "Street width in meters"),
    ("AGE_30_34", "\u0627\u0644\u0641\u0626\u0629 \u0627\u0644\u0639\u0645\u0631\u064a\u0629 \u0645\u0646 30-34", "Age group 30 to 34"),
    ("FEEDER_NO", "\u0631\u0642\u0645 \u0627\u0644\u0645\u063a\u0630\u064a", "Feeder number"),
    ("ACTIVITY_OTHER", "\u0623\u062e\u0631\u0649 - \u0646\u0648\u0639 \u0627\u0644\u0646\u0634\u0627\u0637", "Other answer about the type of activity"),
    ("Q7", "7- \u0645\u0627 \u0647\u0648 \u0646\u0648\u0639 \u0627\u0644\u0645\u0628\u0646\u0649\u061f", "Type of the building"),
    ("LANDUSE", "\u0627\u0644\u0627\u0633\u062a\u062e\u062f\u0627\u0645 \u0627\u0644\u0631\u0626\u064a\u0633\u064a \u0644\u0642\u0637\u0639\u0629 \u0627\u0644\u0623\u0631\u0636", "Main use for the land parcel"),
    ("BLDG_COND", "\u062d\u0627\u0644\u0629 \u0627\u0644\u0645\u0628\u0646\u0649 (Building condition)", "Building condition"),
    ("WATER_NET", "\u0647\u0644 \u064a\u0648\u062c\u062f \u0627\u062a\u0635\u0627\u0644 \u0628\u0634\u0628\u0643\u0629 \u0627\u0644\u0645\u064a\u0627\u0647", "Whether there is a connection to the water network"),
    ("NEAREST_HOSP", "\u0627\u0644\u0645\u0633\u0627\u0641\u0629 \u0625\u0644\u0649 \u0623\u0642\u0631\u0628 \u0645\u0633\u062a\u0634\u0641\u0649", "Distance to the nearest hospital"),
    ("POP_2022", "\u0639\u062f\u062f \u0627\u0644\u0633\u0643\u0627\u0646", "Population, 2022"),
    ("F12", "\u0645\u0644\u0627\u062d\u0638\u0627\u062a \u0639\u0627\u0645\u0629", "General remarks"),
    ("OBJECTID", "\u0631\u0642\u0645 \u0627\u0644\u0645\u0639\u0644\u0645", "Row number assigned by ArcGIS"),
    ("LIGHT_TYPE_6", "\u0646\u0648\u0639 \u0627\u0644\u0643\u0634\u0627\u0641", "Type of the light fixture 6"),
])
def test_an_arabic_alias_is_the_description_of_the_owner(name, alias, expected):
    assert mdgen.suggestion(name, alias, "String", table=meanings.Table([name]))["meaning"] == expected


@pytest.mark.parametrize("alias,personal", [
    ("\u0627\u0633\u0645 \u0631\u0628/\u0629 \u0627\u0644\u0623\u0633\u0631\u0629", True),
    ("\u0627\u0633\u0645 \u0627\u0644\u0628\u0627\u062d\u062b", True),
    ("\u0627\u0633\u0645 \u0627\u0644\u062c\u0627\u0631", True),
    ("\u0627\u0644\u0634\u062e\u0635 \u0627\u0644\u0645\u0633\u0624\u0648\u0644 \u0639\u0646 \u0627\u0644\u0645\u0648\u0642\u0639", True),
    ("\u0627\u0633\u0645 \u0645\u062f\u062e\u0644 \u0627\u0644\u0628\u064a\u0627\u0646\u0627\u062a", True),
    ("\u0627\u0633\u0645 \u0645\u0627\u0644\u0626/\u0629 \u0627\u0644\u0627\u0633\u062a\u0645\u0627\u0631\u0629", True),
    ("\u0627\u0633\u0645 \u0627\u0644\u062f\u0627\u0631\u0633", True),
    ("\u0627\u0644\u062c\u0647\u0629 \u0627\u0644\u0645\u0633\u0624\u0648\u0644\u0629", False),
    ("\u0627\u0644\u0634\u0627\u0631\u0639 \u0627\u0644\u0645\u062c\u0627\u0648\u0631", False),
    ("\u0627\u0633\u0645 \u0627\u0644\u0645\u062f\u0631\u0633\u0629", False),
])
def test_labels_for_people_on_arabic_forms(alias, personal):
    assert mdgen.personal_name("F1", alias) is personal


def test_the_label_of_the_owner_stands_below_the_meaning():
    label = "\u062d\u0627\u0644\u0629 \u0627\u0644\u0645\u0634\u0631\u0648\u0639"
    assert mdgen.source_label({"name": "PROJ_STATUS", "alias": label}) == label
    assert mdgen.source_label({"name": "PROJ_STATUS", "alias": "Project status"}) == ""
    assert mdgen.source_label({"name": "PROJ_STATUS", "alias": label + " someone@example.com"}) == ""
    assert mdgen.source_label({"name": label, "alias": label}) == ""
    assert mdgen.source_label({"name": "PROJ_STATUS", "alias": f"<b>{label}</b>"}) == label
    field = {"name": "PROJ_STATUS", "alias": label, "type": "String", "filled": 1, "values": [["Open", 1]], "personal": False}
    text = mdgen.field_table({"field_meanings": {}}, {"name": "Projects", "fields": [field]})
    assert f"Label in the source: {label}" in text


@pytest.mark.parametrize("name,alias,expected", [
    ("A", "\u0627\u0644\u0645\u0633\u0627\u062d\u0629 \u0628\u0627\u0644\u0645\u062a\u0631 \u0627\u0644\u0645\u0631\u0628\u0639 \u0628\u0634\u0643\u0644 \u062a\u0642\u0631\u064a\u0628\u064a", ""),
    ("MAX_LOAD", "\u0627\u0644\u062d\u0645\u0644 \u0627\u0644\u0623\u0642\u0635\u0649", "Maximum load"),
    ("PREGNANT", "\u062d\u0627\u0644\u0629 \u0627\u0644\u062d\u0645\u0644", "Status of pregnancy"),
    ("BANK", "\u0633\u0639\u0631 \u0635\u0631\u0641 \u0627\u0644\u0639\u0645\u0644\u0629", "Exchange rate of the currency"),
    ("TEACHER_NAME", "\u0627\u0633\u0645 \u0627\u0644\u0645\u0639\u0644\u0645", "Name of the teacher"),
    ("DAYS", "\u0639\u062f\u062f \u0623\u064a\u0627\u0645", "Number of days"),
    ("PRICE", "\u0633\u0639\u0631 \u0633\u0647\u0645", "Price of the share"),
    ("M", "\u0630\u0643\u0648\u0631 \u0645\u062f\u0627\u0631\u0633 \u062a\u0639\u0644\u064a\u0645", "Males of education schools"),
    ("NAME_EN", "\u0627\u0644\u0627\u0633\u0645 \u0628\u0627\u0644\u0639\u0631\u0628\u064a", "Name in English"),
    ("POP_2022", "\u0639\u062f\u062f \u0627\u0644\u0633\u0643\u0627\u0646 2020", "Population, 2022"),
    ("AGENCY", "\u0627\u0644\u0648\u0643\u0627\u0644\u0629 (Ministry of Health)", "Agency"),
    ("ARROW", "\u0627\u0644\u0633\u0647\u0645", "Arrow"),
    ("EYE", "\u0627\u0644\u0639\u064a\u0646", ""),
])
def test_faults_of_the_first_review_of_aliases(name, alias, expected):
    assert (mdgen.suggestion(name, alias, "Double", table=meanings.Table([name])) or {}).get("meaning", "") == expected


@pytest.mark.parametrize("alias", [
    "\u0627\u0633\u0645 \u0627\u0644\u0632\u0648\u062c\u0629",
    "\u0627\u0633\u0645 \u0627\u0644\u0637\u0641\u0644",
    "\u0627\u0633\u0645 \u0627\u0644\u0646\u0627\u062e\u0628",
    "\u0627\u0633\u0645 \u0627\u0644\u0644\u0627\u062c\u0626",
    "\u0627\u0633\u0645 \u0627\u0644\u0645\u062a\u0628\u0631\u0639",
    "\u0627\u0633\u0645 \u0628\u0627\u062d\u062b",
])
def test_names_of_people_that_the_list_explains_are_hidden(alias):
    assert mdgen.personal_name("F1", alias)


def test_the_label_of_the_owner_never_shows_an_address_or_a_person():
    word = "\u0627\u0644\u062d\u0627\u0644\u0629"
    for text in (r" C:\\Users\\Public\\data.xlsx", " gisserver.corp.local", " Mr Sample", " example.com/a?b=1", " https://example.com"):
        assert mdgen.source_label({"name": "ST", "alias": word + text}) == ""
    assert mdgen.source_label({"name": "ST", "alias": word, "personal": True}) == ""


def test_a_very_long_alias_costs_no_time():
    started = time.monotonic()
    for alias in ("\u0627" + " " * 20000 + "b", "\u0639\u062f\u062f" + "\u0627\u0644\u0645\u062f\u0627\u0631\u0633" * 2000):
        assert arabic.Label(alias).meaning() == ""
    assert time.monotonic() - started < 2


@pytest.mark.parametrize("name,alias,expected", [
    ("NUM_LANES", "\u0639\u062f\u062f \u0627\u0644\u0645\u0633\u0627\u0631\u0627\u062a", "Number of lanes"),
    ("BUS_STOP", "\u0645\u0648\u0642\u0641 \u0627\u0644\u062d\u0627\u0641\u0644\u0627\u062a", "Bus stop"),
    ("FAMILIES", "\u0639\u062f\u062f \u0627\u0644\u0627\u0633\u0631\u0629", "Families"),
    ("NUM_BEDS", "\u0639\u062f\u062f \u0627\u0644\u0627\u0633\u0631\u0629", "Number of beds"),
    ("UNDER_CONST", "\u062c\u0627\u0631 \u0627\u0644\u062a\u0646\u0641\u064a\u0630", "Under construction"),
    ("WATER_SOURCE", "\u0627\u0644\u0645\u0648\u0631\u062f \u0627\u0644\u0645\u0627\u0626\u064a", "Water source"),
    ("SEMESTER", "\u0627\u0644\u0641\u0635\u0644 \u0627\u0644\u062f\u0631\u0627\u0633\u064a", "Semester"),
    ("CASE_NO", "\u0631\u0642\u0645 \u0627\u0644\u062d\u0627\u0644\u0629", "Case number"),
    ("PUBLIC_PARKING", "\u0645\u0648\u0642\u0641 \u0639\u0627\u0645", "Public parking"),
    ("SURVEY_DEPT", "\u0642\u0633\u0645 \u0627\u0644\u0645\u0633\u0627\u062d\u0629", "Survey department"),
    ("EYE_CLINIC", "\u0639\u064a\u0627\u062f\u0629 \u0627\u0644\u0639\u064a\u0648\u0646", "Eye clinic"),
    ("SPECIES", "\u0627\u0644\u062c\u0646\u0633", "Species"),
    ("STATUS", "\u062d\u0627\u0644\u0629 \u0627\u0644\u0645\u0634\u0631\u0648\u0639", "Status of the project"),
    ("AREA", "\u0645\u0633\u0627\u062d\u0629 \u0627\u0644\u0642\u0637\u0639\u0629", "Area of the parcel"),
    ("F1", "2010 - \u0639\u062f\u062f \u0627\u0644\u0633\u0643\u0627\u0646", ""),
    ("Q3", "3- \u0639\u062f\u062f \u0627\u0644\u0633\u0643\u0627\u0646", "Population"),
    ("COST", "\u062a\u0643\u0644\u0641\u0629 \u0633\u0627\u0639\u0629", "Cost of the hour"),
])
def test_the_name_decides_between_two_meanings_of_an_arabic_word(name, alias, expected):
    assert (mdgen.suggestion(name, alias, "String", table=context.Table([name])) or {}).get("meaning", "") == expected


@pytest.mark.parametrize("alias,personal", [
    ("\u0627\u0633\u0645 \u0627\u0644\u0637\u0627\u0644\u0628", True),
    ("\u0627\u0633\u0645 \u0627\u0644\u0639\u0627\u0645\u0644", True),
    ("\u0627\u0633\u0645 \u0627\u0644\u062d\u0627\u0631\u0633", True),
    ("\u0627\u0633\u0645 \u0627\u0644\u0623\u0631\u0645\u0644\u0629", True),
    ("\u0627\u0633\u0645 \u0627\u0644\u0645\u0634\u062a\u0631\u064a", True),
    ("\u0627\u0633\u0645 \u0627\u0644\u0645\u062e\u0627\u0644\u0641", True),
    ("\u0627\u0633\u0645 \u0627\u0644\u0645\u062e\u0627\u0644\u0641\u0629", False),
    ("\u0627\u0633\u0645 \u0627\u0644\u0648\u0643\u0627\u0644\u0629", False),
    ("\u0627\u0633\u0645 \u0627\u0644\u0623\u0645\u0627\u0646\u0629", False),
    ("\u0639\u062f\u062f \u0627\u0644\u0637\u0644\u0627\u0628", False),
])
def test_a_name_beside_a_kind_of_person_is_hidden(alias, personal):
    assert mdgen.personal_name("F1", alias) is personal


@pytest.mark.parametrize("name,alias,expected", [
    ("HOUSEHOLDS", "\u0639\u062f\u062f \u0627\u0644\u0627\u0633\u0631\u0629", "Households"),
    ("HH_COUNT", "\u0639\u062f\u062f \u0627\u0644\u0627\u0633\u0631\u0629", "Number of households"),
    ("SEX_CODE", "\u0631\u0645\u0632 \u0627\u0644\u0646\u0648\u0639", "Code of the gender"),
    ("TYPE", "\u0627\u0644\u0646\u0648\u0639", "Type"),
    ("MAP_SCALE", "\u0645\u0642\u064a\u0627\u0633 \u0627\u0644\u0631\u0633\u0645", "Map scale"),
    ("NUM_CASES", "\u0639\u062f\u062f \u0627\u0644\u062d\u0627\u0644\u0627\u062a", "Number of cases"),
    ("ROAD_SIDE", "\u062c\u0647\u0629 \u0627\u0644\u0637\u0631\u064a\u0642", "Side of the road"),
    ("COUNTRY", "\u0627\u0644\u0642\u0637\u0631", "Country"),
    ("SUPPLY", "\u0627\u0644\u0639\u0631\u0636", "Supply"),
    ("ROAD_WIDTH", "\u0639\u0631\u0636 \u0627\u0644\u0637\u0631\u064a\u0642", "Width of the road"),
    ("DAY_NAME", "\u0627\u0633\u0645 \u064a\u0648\u0645", "Name of the day"),
    ("PHASE", "\u0645\u0631\u062d\u0644\u0629 \u062b\u0627\u0646\u064a\u0629", "Second phase"),
    ("FLOW", "\u0627\u0644\u062a\u062f\u0641\u0642 \u0644\u062a\u0631/\u062b\u0627\u0646\u064a\u0629", "Flow"),
    ("HEIGHT_FT", "\u0627\u0644\u0627\u0631\u062a\u0641\u0627\u0639 \u0628\u0627\u0644\u0645\u062a\u0631", "Height in feet"),
    ("HEIGHT_M", "\u0627\u0644\u0627\u0631\u062a\u0641\u0627\u0639 \u0628\u0627\u0644\u0645\u062a\u0631", "Height in meters"),
])
def test_faults_of_the_third_review_of_aliases(name, alias, expected):
    assert mdgen.suggestion(name, alias, "Double", table=mdgen.table_of([name], ""))["meaning"] == expected


@pytest.mark.parametrize("alias,personal", [
    ("\u0627\u0633\u0645 \u0627\u0644\u0645\u062f\u064a\u0646\u0629 \u0643\u0627\u0645\u0644", False),
    ("\u0627\u0644\u0627\u0633\u0645 \u0643\u0627\u0645\u0644", True),
    ("\u0627\u0633\u0645 \u0627\u0644\u0637\u0627\u0644\u0628 \u0643\u0627\u0645\u0644", True),
    ("\u0627\u0633\u0645 \u0627\u0644\u0637\u0627\u0644\u0628 \u0628\u0627\u0644\u0639\u0631\u0628\u064a", True),
    ("\u0627\u0633\u0645 \u0627\u0644\u0645\u062f\u0631\u0633\u0629 \u0628\u0627\u0644\u0639\u0631\u0628\u064a", False),
])
def test_the_full_name_of_a_place_is_no_person(alias, personal):
    table = mdgen.table_of(["F1"], "")
    hint = mdgen.suggestion("F1", alias, "String", table=table) or {}
    assert bool(mdgen.personal_name("F1", alias) or mdgen.suggests_person("F1", alias, hint, table)) is personal


def test_a_label_with_a_telephone_number_is_not_shown():
    assert mdgen.source_label({"name": "S", "alias": "\u0627\u0644\u062d\u0627\u0644\u0629 01012345678"}) == ""
    assert mdgen.source_label({"name": "S", "alias": "\u0627\u0644\u062d\u0627\u0644\u0629 2020"})


@pytest.mark.parametrize("name,alias,expected", [
    ("CASE_STATUS", "\u062d\u0627\u0644\u0629 \u0627\u0644\u0637\u0644\u0628", "Status of the request"),
    ("DIR", "\u0627\u0644\u062c\u0647\u0629", "Direction"),
    ("FLOW_DIR", "\u062c\u0647\u0629 \u0627\u0644\u062a\u062f\u0641\u0642", "Flow direction"),
    ("AGENCY", "\u0627\u0644\u062c\u0647\u0629", "Agency"),
    ("DISCHARGE", "\u0627\u0644\u062a\u0635\u0631\u064a\u0641", "Discharge"),
    ("DECADE", "\u0627\u0644\u0639\u0642\u062f", "Decade"),
    ("DRAIN", "\u0627\u0644\u062a\u0635\u0631\u064a\u0641", "Drainage"),
    ("MAP_SCALE", "\u0645\u0642\u064a\u0627\u0633 \u0627\u0644\u062e\u0631\u064a\u0637\u0629", "Scale of the map"),
    ("LESSOR_NAME", "\u0627\u0633\u0645 \u0627\u0644\u0645\u0624\u062c\u0631", "Name of the lessor"),
    ("SURFACE", "\u0646\u0648\u0639 \u0627\u0644\u062a\u0643\u0633\u064a\u0629 (Asphalt/Concrete)", "Surface"),
    ("IF_THERE", "\u0647\u0644_\u064a\u0648\u062c\u062f_\u062c\u0630\u0648\u0631", "Whether there are roots"),
    ("PLACE_ID", "\u0643\u0648\u062f \u0627\u0644\u0645\u062d\u0627\u0641\u0638\u0629", "Code of the governorate"),
])
def test_faults_of_the_fourth_review_of_aliases(name, alias, expected):
    assert mdgen.suggestion(name, alias, "Double", table=mdgen.table_of([name], ""))["meaning"] == expected


@pytest.mark.parametrize("tail,shown", [(" (02) 2345678", False), (" 055/1234567", False), (" 2020-2021", True)])
def test_every_form_of_a_telephone_number_keeps_the_label_out(tail, shown):
    assert bool(mdgen.source_label({"name": "S", "alias": "\u0627\u0644\u062d\u0627\u0644\u0629" + tail})) is shown
