# SPDX-License-Identifier: Apache-2.0
"""Arabic labels of people, ordinary codes that look like private numbers, and keys that a plain name does not show."""
import pytest

from metadata_author import mdgen

PEOPLE = """\u0627\u0633\u0645 \u0627\u0644\u0625\u0645\u0627\u0645|\u0625\u0645\u0627\u0645 \u0627\u0644\u0645\u0633\u062c\u062f\
|\u0627\u0633\u0645 \u0627\u0644\u0645\u0624\u0630\u0646|\u0627\u0644\u062e\u0637\u064a\u0628\
|\u0627\u0644\u0645\u0634\u0631\u0641|\u0627\u0633\u0645 \u0627\u0644\u0645\u0634\u0631\u0641\
|\u0627\u0644\u0645\u0633\u0624\u0648\u0644|\u0627\u0633\u0645 \u0627\u0644\u0645\u0633\u0624\u0648\u0644\
|\u0627\u0644\u0645\u0633\u062a\u0641\u064a\u062f|\u0627\u0633\u0645 \u0627\u0644\u0645\u0633\u062a\u0641\u064a\u062f\
|\u0627\u0644\u0645\u0633\u062a\u0623\u062c\u0631|\u0627\u0644\u0648\u0643\u064a\u0644\
|\u0627\u0644\u062d\u0627\u0631\u0633|\u0627\u0633\u0645 \u0627\u0644\u0633\u0627\u0643\u0646\
|\u0631\u0628 \u0627\u0644\u0623\u0633\u0631\u0629|\u0648\u0644\u064a \u0627\u0644\u0623\u0645\u0631\
|\u0627\u0633\u0645 \u0627\u0644\u0637\u0627\u0644\u0628|\u0627\u0644\u0637\u0628\u064a\u0628\
|\u0627\u0644\u0645\u0646\u062f\u0648\u0628|\u0627\u0633\u0645 \u0627\u0644\u0645\u0631\u0627\u0642\u0628\
|\u0627\u0644\u0645\u0648\u0638\u0641|\u0627\u0633\u0645 \u0627\u0644\u0645\u0648\u0638\u0641\
|\u0627\u0644\u0645\u0647\u0646\u062f\u0633 \u0627\u0644\u0645\u0634\u0631\u0641|\u0627\u0644\u0633\u0627\u0626\u0642\
|\u0645\u0642\u062f\u0645 \u0627\u0644\u0637\u0644\u0628|\u0627\u0644\u0645\u0631\u0627\u062c\u0639\
|\u0627\u0633\u0645 \u0627\u0644\u0645\u0628\u0644\u063a\
|\u0627\u0644\u0627\u0633\u0645 \u0627\u0644\u0643\u0627\u0645\u0644\
|\u0627\u0644\u0627\u0633\u0645 \u0627\u0644\u0631\u0628\u0627\u0639\u064a\
|\u0627\u0644\u0627\u0633\u0645 \u0627\u0644\u062b\u0644\u0627\u062b\u064a|\u0627\u0633\u0645 \u0627\u0644\u0623\u0628\
|\u0627\u0633\u0645 \u0627\u0644\u0639\u0627\u0626\u0644\u0629|\u0627\u0644\u0644\u0642\u0628\
|\u0627\u0644\u0643\u0646\u064a\u0629|\u062c\u0648\u0627\u0644|\u0627\u0644\u062c\u0648\u0627\u0644\
|\u0631\u0642\u0645 \u0627\u0644\u062c\u0648\u0627\u0644|\u0647\u0627\u062a\u0641\
|\u0631\u0642\u0645 \u0627\u0644\u0647\u0627\u062a\u0641|\u0631\u0642\u0645 \u0627\u0644\u062a\u0648\u0627\u0635\u0644\
|\u0648\u0627\u062a\u0633\u0627\u0628|\u0631\u0642\u0645 \u0627\u0644\u0648\u0627\u062a\u0633\u0627\u0628\
|\u0627\u0644\u0641\u0627\u0643\u0633\
|\u0627\u0644\u0628\u0631\u064a\u062f \u0627\u0644\u0625\u0644\u0643\u062a\u0631\u0648\u0646\u064a\
|\u0627\u0644\u0627\u064a\u0645\u064a\u0644|\u0627\u0644\u0625\u064a\u0645\u064a\u0644\
|\u0628\u0631\u064a\u062f \u0627\u0644\u0645\u062f\u064a\u0631\
|\u0647\u0627\u062a\u0641 \u0627\u0644\u0645\u0646\u0632\u0644|\u0631\u0642\u0645 \u0627\u0644\u0647\u0648\u064a\u0629\
|\u0627\u0644\u0647\u0648\u064a\u0629 \u0627\u0644\u0648\u0637\u0646\u064a\u0629\
|\u0627\u0644\u0633\u062c\u0644 \u0627\u0644\u0645\u062f\u0646\u064a\
|\u0631\u0642\u0645 \u0627\u0644\u0633\u062c\u0644 \u0627\u0644\u0645\u062f\u0646\u064a\
|\u0631\u0642\u0645 \u0627\u0644\u0625\u0642\u0627\u0645\u0629|\u0631\u0642\u0645 \u0627\u0644\u062c\u0648\u0627\u0632\
|\u062c\u0648\u0627\u0632 \u0627\u0644\u0633\u0641\u0631|\u0627\u0644\u0622\u064a\u0628\u0627\u0646\
|\u0631\u0642\u0645 \u0627\u0644\u062d\u0633\u0627\u0628\
|\u0627\u0644\u062d\u0633\u0627\u0628 \u0627\u0644\u0628\u0646\u0643\u064a\
|\u062a\u0627\u0631\u064a\u062e \u0627\u0644\u0645\u064a\u0644\u0627\u062f\
|\u062a\u0627\u0631\u064a\u062e \u0645\u064a\u0644\u0627\u062f \u0627\u0644\u0645\u0627\u0644\u0643\
|\u0633\u0646\u0629 \u0627\u0644\u0645\u064a\u0644\u0627\u062f\
|\u0639\u0646\u0648\u0627\u0646 \u0627\u0644\u0633\u0643\u0646\
|\u0639\u0646\u0648\u0627\u0646 \u0627\u0644\u0645\u0627\u0644\u0643\
|\u062a\u0648\u0642\u064a\u0639 \u0627\u0644\u0645\u0633\u062a\u0644\u0645\
|\u0627\u0633\u0645 \u0627\u0644\u0645\u0633\u062a\u0644\u0645|\u0627\u0644\u0645\u062f\u064a\u0631\
|\u0627\u0633\u0645 \u0627\u0644\u0645\u062f\u064a\u0631\
|\u0645\u062f\u064a\u0631 \u0627\u0644\u0645\u062f\u0631\u0633\u0629\
|\u0627\u0633\u0645 \u0645\u062f\u064a\u0631 \u0627\u0644\u0645\u0634\u0631\u0648\u0639\
|\u0642\u0627\u0626\u062f \u0627\u0644\u0645\u062f\u0631\u0633\u0629|\u0627\u0644\u0645\u0627\u0644\u0643\
|\u0627\u0633\u0645 \u0627\u0644\u0645\u0627\u0644\u0643|\u0635\u0627\u062d\u0628 \u0627\u0644\u0631\u062e\u0635\u0629\
|\u0627\u0633\u0645 \u0635\u0627\u062d\u0628 \u0627\u0644\u0639\u0642\u0627\u0631\
|\u0627\u0644\u0645\u0631\u062e\u0635 \u0644\u0647|\u0627\u0633\u0645 \u0627\u0644\u0645\u062a\u0648\u0641\u0649\
|\u0627\u0644\u0645\u062a\u0648\u0641\u0649|\u0627\u0644\u0645\u0635\u0627\u0628\
|\u0627\u0633\u0645 \u0627\u0644\u0645\u0631\u064a\u0636|\u0627\u0633\u0645 \u0627\u0644\u0639\u0645\u064a\u0644\
|\u0627\u0644\u0639\u0645\u064a\u0644|\u0627\u0644\u0645\u0634\u062a\u0631\u0643\
|\u0627\u0633\u0645 \u0627\u0644\u0645\u0634\u062a\u0631\u0643\
|\u0631\u0642\u0645 \u0631\u062e\u0635\u0629 \u0627\u0644\u0642\u064a\u0627\u062f\u0629\
|\u0631\u0642\u0645 \u0627\u0644\u0644\u0648\u062d\u0629|\u0627\u0633\u0645_\u0627\u0644\u0645\u0627\u0644\u0643\
|\u0627\u0633\u0645 \u0627\u0644\u0645\u0642\u0627\u0648\u0644\
|\u062c\u0648\u0627\u0644 \u0627\u0644\u0645\u0624\u0630\u0646\
|\u0631\u0642\u0645 \u062c\u0648\u0627\u0644 \u0627\u0644\u0627\u0645\u0627\u0645\
|\u0645\u0639\u062f \u0627\u0644\u062a\u0642\u0631\u064a\u0631\
|\u0623\u062f\u062e\u0644 \u0628\u0648\u0627\u0633\u0637\u0629|\u0627\u0644\u0645\u0633\u062a\u062e\u062f\u0645\
|\u0627\u0633\u0645 \u0627\u0644\u0645\u0633\u062a\u062e\u062f\u0645\
|\u0643\u0644\u0645\u0629 \u0627\u0644\u0645\u0631\u0648\u0631|\u0627\u0633\u0645 \u0627\u0644\u0628\u0627\u062d\u062b\
|\u0627\u0633\u0645 \u0627\u0644\u0631\u0627\u0635\u062f|\u0627\u0633\u0645 \u0627\u0644\u0632\u0627\u0626\u0631\
|\u0627\u0644\u0645\u062a\u0628\u0631\u0639|\u0627\u0633\u0645 \u0627\u0644\u0645\u062a\u0628\u0631\u0639\
|\u0627\u0644\u0648\u0627\u0642\u0641|\u0646\u0627\u0638\u0631 \u0627\u0644\u0648\u0642\u0641\
|\u0627\u0633\u0645 \u0627\u0644\u0646\u0627\u0638\u0631|\u0634\u0627\u063a\u0644 \u0627\u0644\u0639\u0642\u0627\u0631\
|\u0627\u0633\u0645 \u0627\u0644\u0623\u0645|\u0627\u0633\u0645 \u0627\u0644\u062c\u062f""".split("|")
PUBLIC = """\u0627\u0633\u0645 \u0627\u0644\u0645\u0633\u062c\u062f|\u0627\u0633\u0645 \u0627\u0644\u062d\u064a\
|\u0627\u0633\u0645 \u0627\u0644\u0634\u0627\u0631\u0639|\u0627\u0633\u0645 \u0627\u0644\u0645\u062f\u064a\u0646\u0629\
|\u0627\u0633\u0645 \u0627\u0644\u0645\u0646\u0634\u0623\u0629\
|\u0627\u0633\u0645 \u0627\u0644\u0645\u0634\u0631\u0648\u0639\
|\u0627\u0633\u0645 \u0627\u0644\u0645\u062f\u0631\u0633\u0629|\u0631\u0642\u0645 \u0627\u0644\u0642\u0637\u0639\u0629\
|\u0631\u0642\u0645 \u0627\u0644\u0645\u0628\u0646\u0649|\u0631\u0642\u0645 \u0627\u0644\u0645\u062e\u0637\u0637\
|\u0631\u0642\u0645 \u0627\u0644\u0631\u062e\u0635\u0629|\u0631\u0642\u0645 \u0627\u0644\u0628\u0644\u0643\
|\u0627\u0633\u0645 \u0627\u0644\u0628\u0644\u062f\u064a\u0629\
|\u0627\u0633\u0645 \u0627\u0644\u0645\u0646\u0637\u0642\u0629|\u0639\u062f\u062f \u0627\u0644\u0637\u0644\u0627\u0628\
|\u0639\u062f\u062f \u0627\u0644\u0633\u0643\u0627\u0646\
|\u0639\u062f\u062f \u0627\u0644\u0645\u0633\u062a\u0641\u064a\u062f\u064a\u0646\
|\u0639\u062f\u062f \u0627\u0644\u0645\u0648\u0638\u0641\u064a\u0646\
|\u062d\u0627\u0644\u0629 \u0627\u0644\u0637\u0631\u064a\u0642|\u0646\u0648\u0639 \u0627\u0644\u0645\u0627\u0644\u0643\
|\u0646\u0648\u0639 \u0627\u0644\u0645\u0644\u0643\u064a\u0629\
|\u0627\u0644\u062c\u0647\u0629 \u0627\u0644\u0645\u0627\u0644\u0643\u0629\
|\u062c\u0647\u0629 \u0627\u0644\u0625\u0634\u0631\u0627\u0641\
|\u0627\u0644\u062c\u0647\u0629 \u0627\u0644\u0645\u0633\u0624\u0648\u0644\u0629\
|\u0627\u0633\u0645 \u0627\u0644\u062c\u0647\u0629|\u0627\u0633\u0645 \u0627\u0644\u0648\u0627\u062f\u064a\
|\u0627\u0633\u0645 \u0627\u0644\u0628\u0626\u0631|\u0627\u0633\u0645 \u0627\u0644\u062d\u062f\u064a\u0642\u0629\
|\u0627\u0644\u0631\u0645\u0632 \u0627\u0644\u0628\u0631\u064a\u062f\u064a\
|\u062a\u0627\u0631\u064a\u062e \u0627\u0644\u0625\u0646\u0634\u0627\u0621\
|\u062a\u0627\u0631\u064a\u062e \u0627\u0644\u0631\u062e\u0635\u0629\
|\u062c\u0646\u0633 \u0627\u0644\u0645\u062f\u0631\u0633\u0629|\u0627\u0644\u0645\u0631\u062d\u0644\u0629\
|\u0627\u0644\u0645\u0628\u0644\u063a \u0628\u0627\u0644\u0631\u064a\u0627\u0644\
|\u0645\u0628\u0644\u063a \u0627\u0644\u0639\u0642\u062f|\u0642\u064a\u0645\u0629 \u0627\u0644\u0639\u0642\u062f\
|\u0645\u0633\u0627\u062d\u0629 \u0627\u0644\u0645\u0633\u0643\u0646\
|\u062d\u0633\u0627\u0628 \u0627\u0644\u0643\u0645\u064a\u0627\u062a|\u0639\u062f\u062f \u0627\u0644\u0623\u0633\u0631\
|\u0646\u0633\u0628\u0629 \u0627\u0644\u0623\u0645\u064a\u0629\
|\u0645\u0639\u062f\u0644 \u0627\u0644\u0645\u0648\u0627\u0644\u064a\u062f\
|\u0633\u0643\u0646 \u0627\u0644\u0637\u0644\u0627\u0628|\u0645\u0633\u062c\u062f \u0627\u0644\u0625\u0645\u0627\u0645\
|\u0634\u0627\u0631\u0639 \u0627\u0644\u0625\u0645\u0627\u0645\
|\u0639\u062f\u062f \u0627\u0644\u0645\u0634\u062a\u0631\u0643\u064a\u0646\
|\u0646\u0648\u0639 \u0627\u0644\u0645\u0633\u062a\u0641\u064a\u062f\
|\u0645\u0648\u0642\u0639 \u0627\u0644\u0645\u0633\u062c\u062f\
|\u0625\u062d\u062f\u0627\u062b\u064a \u0627\u0644\u0633\u064a\u0646\u0627\u062a\
|\u062e\u0637 \u0627\u0644\u0639\u0631\u0636|\u0627\u0644\u0627\u0633\u0645\
|\u0627\u0644\u0627\u0633\u0645 \u0628\u0627\u0644\u0639\u0631\u0628\u064a|\u0645\u0644\u0627\u062d\u0638\u0627\u062a\
|\u0627\u0644\u0648\u0635\u0641|\u0627\u0644\u0625\u062f\u0627\u0631\u0629\
|\u0625\u062f\u0627\u0631\u0629 \u0627\u0644\u062a\u0639\u0644\u064a\u0645\
|\u0631\u0642\u0645 \u0627\u0644\u0645\u062d\u0637\u0629|\u0631\u0642\u0645 \u0627\u0644\u0639\u062f\u0627\u062f\
|\u0631\u0642\u0645 \u0627\u0644\u0635\u0643|\u0645\u0646\u0633\u0648\u0628 \u0627\u0644\u0645\u064a\u0627\u0647\
|\u0637\u0628\u064a\u0639\u0629 \u0627\u0644\u0623\u0631\u0636\
|\u0645\u0631\u0643\u0632 \u0627\u0644\u0623\u0645\u0631\u0627\u0636\
|\u0639\u0645\u0631 \u0627\u0644\u0645\u0628\u0646\u0649|\u0639\u0645\u0631 \u0627\u0644\u0623\u0635\u0644\
|\u0645\u0648\u0642\u0639 \u0627\u0644\u0645\u062f\u0631\u0633\u0629 \u0627\u0644\u0625\u0644\u0643\u062a\u0631\u0648\u0646\u064a\
|\u0631\u0642\u0645 \u0627\u0644\u0637\u0648\u0627\u0631\u0626""".split("|")


def scan(*columns):
    fields = [(name, alias, kind, {}) for name, alias, kind, _ in columns]
    layer = {"name": "Sites", "geometry": "table", "count": 0, "notes": [], "filtered": False,
             "fields": mdgen.profile(fields, zip(*(values for *_, values in columns)))}
    mdgen.suggest_fields([layer])
    return {field["name"]: field for field in layer["fields"]}


def key_of(*columns):
    return [name for name, field in scan(*columns).items() if field.get("key")]


@pytest.mark.parametrize("label", PEOPLE)
def test_an_arabic_label_of_a_person_is_hidden_as_a_name_and_as_an_alias(label):
    values = [f"value {n}" for n in range(5)]
    found = scan((label, "", "String", values), ("FLD_7", label, "String", values))
    assert all(field["personal"] and "values" not in field for field in found.values())


@pytest.mark.parametrize("label", PUBLIC)
def test_an_arabic_label_of_a_place_or_a_count_stays_visible(label):
    assert not scan(("FLD_7", label, "String", ["a", "b"]))["FLD_7"]["personal"]


def test_a_teacher_and_a_landmark_share_one_arabic_word():
    word = "\u0627\u0633\u0645 \u0627\u0644\u0645\u0639\u0644\u0645"
    assert not scan(("NAME_1", word, "String", ["a", "b"]))["NAME_1"]["personal"]
    beside = scan(("NAME_1", word, "String", ["a", "b"]), ("SCH", "\u0627\u0633\u0645 \u0627\u0644\u0645\u062f\u0631\u0633\u0629", "String", ["c", "d"]))
    assert beside["NAME_1"]["personal"] and not beside["SCH"]["personal"]


@pytest.mark.parametrize("name", ["student_name", "ImamName", "MUEZZIN_NM", "donor_name"])
def test_more_roles_in_english(name):
    assert mdgen.personal_name(name) and not mdgen.personal_name("no_students")


@pytest.mark.parametrize("value", [
    "BLDRE-010875-2026", "CR1170024722", "G0362.DE340D58-3700-420F-A0D4-E98F1285AFB7",
    "76bf6073-e2a1-41ad-be63-d5c38fa1fa2b", "BASIC EDUCATION", "Basic School of Accra"])
def test_ordinary_codes_and_names_stay_visible(value):
    assert not mdgen.looks_personal(value)


@pytest.mark.parametrize("value", [
    "0501234567", "Tel-050123-4567", "TEL-050123-4567", "ID1012345678", "SA1012345678", "Ali0501234567", "XY0501234567",
    "1012345678", "501234567", "50 123 4567", "Basic dXNlcjpwYXNz", "Basic abc", "DE89 3704 0044 0532 0130 00"])
def test_private_numbers_and_logins_stay_hidden(value):
    assert mdgen.looks_personal(value)


def test_a_postal_code_leads_to_no_house():
    assert mdgen.personal_name("ADDRESS_CODE") and mdgen.personal_name("addr_code")
    assert mdgen.personal_name("ADDRESS_POSTAL") and mdgen.personal_name("AddrPostal", "Address (Postal)")
    found = scan(("postal_code", "", "String", ["534064680", "55403-1232"]), ("addr_postcode", "", "String", ["75018", "75011"]),
                 ("owner_addr_zip", "", "String", ["75018", "75011"]), ("address", "", "String", ["1 Main St", "2 Main St"]))
    assert [field["personal"] for field in found.values()] == [False, False, True, True]


def test_only_an_openstreetmap_number_excuses_its_field():
    assert not scan(("osm_id", "", "String", ["1016079537", "way/7"]))["osm_id"]["personal"]
    assert scan(("osm_id", "", "String", ["0512345678", "way/7"]))["osm_id"]["personal"]


def test_latin_words_beside_arabic_ones_are_read_too():
    assert mdgen.personal_name("\u0646\u0648\u0639 \u0627\u0644\u0647\u0648\u064a\u0629 owner_name")


NUMBERS = range(1000, 1120)


@pytest.mark.parametrize("name,alias,kind,form", [
    ("idbase", "", "Integer", int), ("katasternummer", "", "String", str), ("numero_dossier", "", "Integer", int),
    ("ins", "", "String", str), ("permitnumber1", "", "String", "BLD-{}".format), ("trigram", "", "String", "BRO{}".format),
    ("PRCL", "Parcel ID", "Integer", int), ("PRCL", "\u0631\u0642\u0645 \u0627\u0644\u0642\u0637\u0639\u0629", "Integer", int), ("FLD_1", "\u0645\u0639\u0631\u0641 \u0627\u0644\u0623\u0635\u0644", "String", str)])
def test_a_likely_name_needs_many_different_values(name, alias, kind, form):
    values = [form(n) for n in NUMBERS]
    assert key_of((name, alias, kind, values)) == [name]
    assert not key_of((name, alias, kind, [*values[:-1], values[0]]))
    assert not key_of((name, alias, kind, [*values[:-1], None]))
    assert not key_of((name, alias, kind, values[:99]))


@pytest.mark.parametrize("name,alias,form", [
    ("idade", "", int), ("hausnummer", "", int), ("altura", "", int), ("ORIG_FID", "", int), ("FLD_1", "\u0631\u0642\u0645 \u0627\u0644\u0634\u0627\u0631\u0639", int),
    ("title", "", "Site {}".format), ("time", "", "12h{}".format), ("title", "", str)])
def test_other_different_values_are_no_key(name, alias, form):
    values = [form(n) for n in NUMBERS]
    assert not key_of((name, alias, "Integer" if form is int else "String", values))


def test_an_alias_that_says_number_of_is_no_key():
    assert not key_of(("baum_nr", "Number of trees", "Integer", NUMBERS)) and key_of(("baum_nr", "", "Integer", NUMBERS))


@pytest.mark.parametrize("name,alias", [
    ("POP", "Inhabitants number"), ("VEHICLES", "Vehicles No."), ("CASES", "Confirmed Covid"), ("BID_SAR", "Winning bid"), ("idosos", ""),
    ("USED", "Capacity No"), ("personen_nr", ""), ("VehiclesNo", "Vehicles No."), ("inhabitants_number_2020", ""),
    ("trees_num_2", ""), ("besuchernummer", ""), ("area_nr", ""), ("idpop", ""), ("ELEV", "Elevation code"),
    ("CARS", "\u0639\u062f\u062f \u0627\u0644\u0645\u0631\u0643\u0628\u0627\u062a")])
def test_a_count_with_an_alias_like_a_number_is_no_key(name, alias):
    assert not key_of((name, alias, "Integer", NUMBERS))
    # The code of the station is the key, wherever it stands.
    codes = [f"TS-{n}" for n in NUMBERS]
    assert key_of((name, alias, "Integer", NUMBERS), ("STATION", "", "String", codes)) == ["STATION"]


def test_a_text_code_comes_before_a_doubtful_number():
    assert key_of(("baum_nr", "", "Integer", NUMBERS), ("tag", "", "String", [f"TS-{n}" for n in NUMBERS])) == ["tag"]


def test_a_clear_key_wins_over_a_likely_one():
    assert key_of(("trigram", "", "String", [f"BRO{n}" for n in NUMBERS]), ("site_id", "", "Integer", NUMBERS)) == ["site_id"]


@pytest.mark.parametrize("text", [
    "Basic but clean. No soap", "SCHOOL FOR BASIC EDUCATION/CYCLE 1",
    "https://example.org/2012-05-15-12-29-06/page", "https://www.openstreetmap.org/way/1016079537"])
def test_prose_and_public_numbers_name_nobody(text):
    assert not mdgen._sensitive_value(text)


@pytest.mark.parametrize("text", [
    "Mrs Smith, 1 High Street", "Mr John Smith", "Mr Smith lives in Church Road", "Basic but=", "Basic dXNlcjpwYXNz/abcd",
    "id2024030006", "tel1012345678", "https://example.org/user/1016079537"])
def test_people_near_streets_and_numbers_stay_hidden(text):
    assert mdgen._sensitive_value(text)


@pytest.mark.parametrize(("name", "kind", "value", "hidden"), [
    ("osm_id", "String", "1016079537", False), ("meta_osm_id", "String", "way/1016079537", False),
    ("osm_id", "Double", 1016079537.0, False), ("osm_id", "String", "a@example.org", True),
    ("osm_user", "String", "1016079537", True), ("person_id", "Double", 1016079537.0, True)])
def test_openstreetmap_numbers_are_not_identity_numbers(name, kind, value, hidden):
    assert mdgen.profile([(name, name, kind, {})], iter([(value,)]))[0]["personal"] is hidden


@pytest.mark.parametrize("label", [
    "\u0627\u0644\u0631\u0642\u0645 \u0627\u0644\u0648\u0638\u064a\u0641\u064a", "\u0631\u0642\u0645 \u0627\u0644\u0645\u0644\u0641 \u0627\u0644\u0637\u0628\u064a",
    "\u0631\u0642\u0645 \u0628\u0637\u0627\u0642\u0629 \u0627\u0644\u0623\u062d\u0648\u0627\u0644"])
def test_arabic_numbers_of_employees_and_patients_are_hidden(label):
    assert scan(("FLD_7", label, "String", ["7", "8"]))["FLD_7"]["personal"]
    assert mdgen.personal_number("OBJECTID", label, "", {"name": "Sites", "fields": []})


@pytest.mark.parametrize("label", [
    "\u062a\u0627\u0631\u064a\u062e \u0645\u064a\u0644\u0627\u062f\u0647",
    "\u062a\u0627\u0631\u064a\u062e (\u0645) \u0627\u0644\u0645\u064a\u0644\u0627\u062f",
    "\u062a\u0627\u0631\u064a\u062e \u0648\u0645\u0643\u0627\u0646 \u0627\u0644\u0645\u064a\u0644\u0627\u062f",
    "\u0646\u0648\u0639 \u0627\u0644\u0647\u0648\u064a\u0629 \u0648\u0631\u0642\u0645\u0647\u0627",
    "\u0646\u0648\u0639 \u0648\u0631\u0642\u0645 \u0627\u0644\u0647\u0648\u064a\u0629",
    "\u062c\u0647\u0629 \u0627\u0644\u0645\u0627\u0644\u0643 \u0648\u0647\u0627\u062a\u0641\u0647",
    "\u062c\u0647\u0629 \u0627\u0644\u0645\u0627\u0644\u0643",
    "\u062a\u0627\u0631\u064a\u062e \u0627\u0646\u062a\u0647\u0627\u0621 \u0627\u0644\u0647\u0648\u064a\u0629",
    "\u062d\u0627\u0644\u0629 \u0627\u0644\u0645\u0631\u064a\u0636",
    "\u062d\u0627\u0644\u0629 \u0627\u0644\u0645\u0633\u062a\u0641\u064a\u062f",
    "\u062d\u0627\u0644\u0629 \u0627\u0644\u0645\u0648\u0638\u0641",
    "\u0641\u0626\u0629 \u062f\u0645 \u0627\u0644\u0645\u0631\u064a\u0636",
    "\u0646\u0648\u0639 \u0627\u0644\u0639\u0642\u0627\u0631 \u0648\u0627\u0633\u0645 \u0627\u0644\u0645\u0627\u0644\u0643",
    "\u0646\u0648\u0639 \u0627\u0644\u0645\u0627\u0644\u0643 \u0648\u0627\u0633\u0645\u0647",
    "\u0639\u062f\u062f \u0627\u0644\u0623\u0641\u0631\u0627\u062f \u0648\u0647\u0627\u062a\u0641 \u0627\u0644\u0645\u0627\u0644\u0643",
    "\u0627\u0644\u0631\u0645\u0632 \u0627\u0644\u0628\u0631\u064a\u062f\u064a \u0648\u0639\u0646\u0648\u0627\u0646 \u0627\u0644\u0645\u0646\u0632\u0644",
    "\u0646\u0648\u0639 \u0627\u0644\u0625\u062b\u0628\u0627\u062a \u0648\u0631\u0642\u0645 \u0627\u0644\u0647\u0648\u064a\u0629",
    "\u0625\u062c\u0645\u0627\u0644\u064a \u0631\u0627\u062a\u0628 \u0627\u0644\u0645\u0648\u0638\u0641",
    "\u0646\u0633\u0628\u0629 \u0625\u0639\u0627\u0642\u0629 \u0627\u0644\u0645\u0633\u062a\u0641\u064a\u062f",
    "\u0625\u062c\u0645\u0627\u0644\u064a \u062f\u062e\u0644 \u0627\u0644\u0645\u0633\u062a\u0641\u064a\u062f",
    "\u0645\u0639\u062f\u0644 \u0633\u0643\u0631 \u0627\u0644\u0645\u0631\u064a\u0636",
    "\u0639\u062f\u062f \u063a\u064a\u0627\u0628 \u0627\u0644\u0645\u0648\u0638\u0641",
    "\u0639\u062f\u062f \u0632\u0648\u062c\u0627\u062a \u0627\u0644\u0645\u0633\u062a\u0641\u064a\u062f",
    "\u0645\u062a\u0648\u0633\u0637 \u062f\u062e\u0644 \u0627\u0644\u0645\u0633\u062a\u0641\u064a\u062f",
    "\u0645\u062c\u0645\u0648\u0639 \u062f\u064a\u0648\u0646 \u0627\u0644\u0645\u0627\u0644\u0643",
])
def test_a_second_thing_a_condition_or_a_date_of_someone_stays_hidden(label):
    assert scan(("FLD_7", label, "String", ["value 1", "value 2"]))["FLD_7"]["personal"]


@pytest.mark.parametrize("label", [
    "\u0645\u0642\u062f\u0645 \u0627\u0644\u062e\u062f\u0645\u0629",
    "\u0645\u0631\u0634\u062d \u0627\u0644\u0645\u064a\u0627\u0647",
    "\u0643\u0627\u062a\u0628 \u0627\u0644\u0639\u062f\u0644",
    "\u0623\u0645\u0627\u0645 \u0627\u0644\u0645\u0634\u0631\u0648\u0639",
    "\u0639\u062f\u062f \u0627\u0644\u0645\u0644\u0627\u0643",
    "\u0641\u0626\u0629 \u0627\u0644\u0645\u0633\u062a\u0641\u064a\u062f\u064a\u0646",
])
def test_an_office_a_thing_or_a_count_names_nobody(label):
    assert not scan(("FLD_7", label, "String", ["a", "b"]))["FLD_7"]["personal"]


@pytest.mark.parametrize("text", [
    "+55 11 91000-2000", "+55 (21) 98765-4321", "+966 55123-4567", "0 55123-4567", "50123-4567", "call 50123-4567", "+1 21255-5123",
    *(f"{word}1012345678" for word in ("NIN", "nin", "CID", "CIV", "UID", "EID", "SSN", "CEL", "GSM", "WA", "CARD", "ALI", "VA")),
    "CEL2025550123", "GSM-050123-2045", "ALI-050123-2012", "IQAMA-101234-2010", "NIN-101234-2010", "CASE-050123-2012", "1234-CR1012345678",
    "Basic admin:Secret99", "Basic hunter:two", "basic auth hunter2", "Basic letmein", "Basic password", "Basic ADMIN/PASS",
    "Basic QUJDREVG", "Basic data:pass", "Basic training YWRtaW46cGFzcw==", "Basic data-YWRtaW4=", "Basic Education:pass", "Mr John Lane complained", "Ms Sarah Lane", "Mr David Street called",
    "Mr Peter Lane, 12 High St"])
def test_what_can_be_a_number_a_login_or_a_name_stays_hidden(text):
    assert mdgen._sensitive_value(text)
    assert scan(("ref", "", "String", [text, "other", "more"]))["ref"]["personal"]


@pytest.mark.parametrize("name,kind,form", [
    ("price_txt", "String", "SAR{}.50"), ("logged", "String", "Jan-01-{}"), ("reading", "String", "T{}.0"), ("lat", "String", "N24.00{}"),
    ("num_visitors", "Integer", int), ("numero_habitants", "Integer", int), ("total_nr", "Integer", int), ("idrate", "Integer", int),
    ("sw", "String", "v1.{}"), ("fare_price", "String", "SAR{}"),
    ("photo", "String", "IMG_{}.jpg"), ("depth", "String", "D{}m"), ("num_aadt", "Integer", int),
    ("cost_inr", "Integer", int), ("num_poblacion", "Integer", int), ("num_capacity", "Integer", int), ("num_parcels", "Integer", int), ("num_lots", "Integer", int),
    ("num_station_visits", "Integer", int), ("check_ins", "Integer", int), ("visits_nr", "Integer", int), ("trees_nr", "Integer", int), ("val", "String", "SAR{}"),
    ("doc", "String", "DOC{}.pdf"), ("period", "String", "W10-{}"), ("einwohner_nr", "Integer", int),
    ("attachment", "String", "IMG_{}"), ("coord", "String", "E48{}")])
def test_an_amount_a_date_or_a_count_is_no_key(name, kind, form):
    assert not key_of((name, "", kind, [form(n) if form is int else form.format(n) for n in NUMBERS]))
