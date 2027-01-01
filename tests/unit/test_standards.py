# SPDX-License-Identifier: Apache-2.0
"""DCAT-AP and Croissant records built from an invented survey."""
import csv
import hashlib
import os
from datetime import date, datetime, time, timezone

import pytest

from metadata_author import mdgen, profile, standards

TREES, VISITS = "Survey\\City trees (2024)", "Visits"
SECRET = "Nora Example"
ANSWERS = {
    "title_en": "City trees", "purpose_en": "Trees looked after by the city.", "owner": "Parks inventory team",
    "update_frequency": "Quarterly", "classification": "Public", "topic_category": "environment",
    "licence_id": "CC-BY-4.0", "contact": "Asset information desk", "keywords_en": ["trees", "parks"],
    "ai_use": "Ask the owner", "dataset_page": "https://example.org/city trees", "published": "2026-02-07",
    "version": "1.0.0", "fields": {TREES + "/height_m": {"meaning_en": "Height above ground", "unit": "m"}},
}
TREE_ROWS = [(i, 1 + i % 2, 2.5 + i % 7, datetime(2020, 1, 1 + i % 28), SECRET) for i in range(1, 61)]
VISIT_ROWS = [(i, 1 + i % 60, "ok") for i in range(1, 121)]


def layer(name, columns, rows, **more):
    return {"name": name, "count": len(rows), "geometry": "table", "crs": "", "extent_wgs84": None, "notes": [],
            "filtered": False, "fields": mdgen.profile([(*c, {}) if len(c) == 3 else c for c in columns], rows), **more}


@pytest.fixture
def survey():
    layers = [
        layer(TREES, [("tree_id", "", "Integer"), ("species_cd", "", "SmallInteger", {1: "Date palm", 2: "Acacia", 3: "Olive"}),
                      ("height_m", "", "Double"), ("planted", "", "Date"), ("owner_name", "", "String")], TREE_ROWS,
              geometry="points", extent_wgs84=[46.5, 24.5, 46.9, 24.9]),
        layer(VISITS, [("visit_id", "", "Integer"), ("tree_id", "", "Integer"), ("note", "", "String")], VISIT_ROWS)]
    mdgen.suggest_fields(layers)
    return profile.profile_doc("Trees", layers, {}, "014", date(2026, 2, 7), ANSWERS)


@pytest.fixture
def downloads(tmp_path):
    result = {}
    for name, file, header, rows in (
            (TREES, "trees.csv", ("tree_id", "species_cd", "height_m", "planted", "owner_name"), TREE_ROWS),
            (VISITS, "visits.csv", ("visit_id", "tree_id", "note"), VISIT_ROWS)):
        path = tmp_path / file
        with open(path, "w", newline="", encoding="utf-8") as output:
            csv.writer(output).writerows([header, *rows])
        result[name] = {"url": "https://example.org/data/" + file, **standards.fingerprint(path)}
    return result


def dataset_of(document):
    return document["@graph"][2]


def test_every_choice_has_an_eu_code():
    assert set(standards._FREQUENCY) == set(mdgen.FREQUENCIES)
    assert set(standards._ACCESS) == set(mdgen.CLASSIFICATIONS)
    mapped = [topic for _, topics in standards._THEMES.values() for topic in topics]
    assert len(mapped) == len(set(mapped)) and set(mapped) < set(mdgen.TOPICS)
    assert standards.theme("transportation")[0] == "TRAN" and standards.theme("structure") is None


def test_fingerprint_holds_no_folder(tmp_path):
    path = tmp_path / "a.csv"
    path.write_bytes(b"x" * 3_000_000)
    calls = []
    facts = standards.fingerprint(path, lambda: calls.append(1))
    assert facts == {"file": "a.csv", "size": 3_000_000, "sha256": hashlib.sha256(b"x" * 3_000_000).hexdigest()}
    assert len(calls) == 3


def test_catalogue_without_downloads(survey):
    answers = {k: v for k, v in ANSWERS.items() if k not in ("dataset_page", "published", "version")}
    dataset = dataset_of(standards.dcat_ap(answers, survey))
    assert dataset["@id"] == "_:dataset" and "dcat:distribution" not in dataset
    assert dataset["dct:accrualPeriodicity"]["@id"].endswith("/frequency/QUARTERLY")
    assert dataset["dct:spatial"]["dcat:bbox"]["@value"].startswith("POLYGON((46.5 24.5, 46.9 24.5")
    # The trees have a hidden owner, so their dates stay out of the period too.
    assert "dct:temporal" not in dataset
    assert "dcat:theme" not in dataset_of(standards.dcat_ap({**answers, "topic_category": "structure"}, survey))


def test_own_terms_stay_words(survey, downloads):
    answers = {**ANSWERS, "licence_id": "", "licence": "Internal use only."}
    entry = dataset_of(standards.dcat_ap(answers, survey, downloads))["dcat:distribution"][0]
    assert "dct:license" not in entry and entry["dct:rights"]["rdfs:label"]["@value"].startswith("Internal use only.\nAI use: ")
    assert standards.croissant(answers, survey, downloads)["license"]["description"] == "Internal use only."


@pytest.mark.parametrize("change,label", [
    (lambda a, d: a.pop("dataset_page"), ("Dataset page", None)), (lambda a, d: a.pop("published"), ("Publication date", None)),
    (lambda a, d: d.clear(), ("Download files", None)),
    (lambda a, d: d[VISITS].pop("url"), (standards.ADDRESS, VISITS)),
    (lambda a, d: d[VISITS].pop("sha256"), (standards.FILE, VISITS)),
    (lambda a, d: d[VISITS].update(file="visits.zip"),
     (standards.COLUMNS, VISITS)),
])
def test_names_what_croissant_lacks(survey, downloads, change, label):
    answers = dict(ANSWERS)
    change(answers, downloads)
    assert standards.missing_for_croissant(answers, survey, downloads) == [label]
    with pytest.raises(ValueError):
        standards.croissant(answers, survey, downloads)


def test_croissant_carries_the_dictionary(survey, downloads):
    record = standards.croissant(ANSWERS, survey, downloads)
    trees, visits, codes = record["recordSet"]
    assert trees["name"] == TREES and trees["@id"] == "layers/Survey_City_trees_2024"
    assert trees["key"] == {"@id": trees["@id"] + "/tree_id"}
    fields = {field["name"]: field for field in trees["field"]}
    assert fields["height_m"]["description"] == "Height above ground. Unit: m."
    assert fields["species_cd"]["references"] == {"field": {"@id": codes["@id"] + "/code"}}
    assert [list(row.values()) for row in codes["data"]] == [[1, "Date palm"], [2, "Acacia"], [3, "Olive"]]
    assert visits["field"][1]["references"] == {"field": trees["key"]}
    assert record["url"] == "https://example.org/city%20trees"
    assert "Ask the owner" in record["usageInfo"]["description"]
    del downloads[TREES]
    visits, = standards.croissant(ANSWERS, survey, downloads)["recordSet"]
    assert "references" not in visits["field"][1]


def test_personal_values_and_folders_stay_out(survey, downloads, tmp_path):
    for field in survey["layers"][0]["fields"]:
        if field["name"] == "owner_name":
            field["codes"] = [{"code": SECRET, "label": SECRET, "count": 1}]
    for document in (standards.dcat_ap(ANSWERS, survey, downloads), standards.croissant(ANSWERS, survey, downloads)):
        text = profile.dumps(document)
        assert SECRET not in text and str(tmp_path) not in text and tmp_path.name not in text


def test_copying_ban_reaches_both_files(survey, downloads):
    answers = {**ANSWERS, "prohibit_copying": True}
    for document in (standards.dcat_ap(answers, survey, downloads), standards.croissant(answers, survey, downloads)):
        assert "Scraping and copying are prohibited." in profile.dumps(document)


def test_page_routes_after_a_hash_stay_different(survey):
    ids = {dataset_of(standards.dcat_ap({**ANSWERS, "dataset_page": "https://example.org/p" + end}, survey))["@id"]
           for end in ("", "#/a", "#/b")}
    assert ids == {"https://example.org/p#dataset", "https://example.org/p#/a.dataset", "https://example.org/p#/b.dataset"}


def test_extent_off_the_globe_is_left_out(survey):
    survey["layers"][1]["extent_wgs84"] = [500000, 2700000, 501000, 2701000]
    assert standards.impossible_extents(survey) == [survey["layers"][1]["name"]]
    assert "500000" not in profile.dumps(standards.dcat_ap(ANSWERS, survey))


@pytest.mark.parametrize("links,kept", [
    ("ab ba", 1), ("aa", 0), ("ab bc ca", 2), ("ab ac bc", 3)])
def test_no_circle_of_links(links, kept):
    layers = [{"name": name, "fields": [{"name": field, "type": "Integer", "personal": False}
                                         for field in ("id", "to_a", "to_b", "to_c")]} for name in "abc"]
    document = {"relationships": [{"from": one, "from_field": f"to_{two}", "to": two, "to_field": "id"}
                                  for one, two in links.split()]}
    downloads = dict.fromkeys("abc", {"file": "x.csv"})
    assert [len(part) for part in standards._links(document, layers, downloads)] == [kept, len(links.split()) - kept]


def coded_survey(tmp_path, ending, write):
    """Two tables joined on codes such as 01, which a CSV reader takes for numbers."""
    rows = {"Zones": [(f"{i:02}", f"Zone {i}") for i in range(1, 31)],
            "Wells": [(i, f"{1 + i % 30:02}", str(1 + i % 2)) for i in range(1, 61)]}
    layers = [layer("Zones", [("zone_code", "", "String"), ("title", "", "String")], rows["Zones"]),
              layer("Wells", [("well_id", "", "Integer"), ("zone_code", "", "String"),
                              ("state_cd", "", "String", {"1": "Open", "2": "Shut"})], rows["Wells"])]
    mdgen.suggest_fields(layers)
    document = profile.profile_doc("Wells", layers, {}, "014", date(2026, 2, 7), ANSWERS)
    document["relationships"] = [{"from": "Wells", "from_field": "zone_code", "to": "Zones", "to_field": "zone_code"}]
    downloads = {}
    for item in layers:
        path = tmp_path / (item["name"] + ending)
        write(path, [field["name"] for field in item["fields"]], rows[item["name"]])
        downloads[item["name"]] = {"url": path.name, **standards.fingerprint(path)}
    return document, downloads


def write_csv(path, header, rows):
    with open(path, "w", newline="", encoding="utf-8") as output:
        csv.writer(output).writerows([header, *rows])


def write_parquet(path, header, rows):
    pyarrow = pytest.importorskip("pyarrow")
    pytest.importorskip("pyarrow.parquet").write_table(pyarrow.table(dict(zip(header, map(list, zip(*rows))))), path)


@pytest.mark.parametrize("ending,write", [(".csv", write_csv), (".parquet", write_parquet)])
def test_text_codes_and_links_can_be_read(tmp_path, ending, write):
    document, downloads = coded_survey(tmp_path, ending, write)
    record = standards.croissant(ANSWERS, document, downloads)
    fields = {field["name"]: field for field in record["recordSet"][1]["field"]}
    parquet = ending == ".parquet"
    assert ("references" in fields["zone_code"], "references" in fields["state_cd"]) == (parquet, parquet)
    assert parquet or ("Refers to zone_code in Zones." in fields["zone_code"]["description"]
                       and "The labels are in state_cd codes of Wells." in fields["state_cd"]["description"])
    assert standards.dropped_links(document, downloads) == (0 if parquet else 1)
    reader = pytest.importorskip("mlcroissant")
    path = tmp_path / "wells.croissant.jsonld"
    path.write_text(profile.dumps(record), encoding="utf-8")
    for name, count in (("Zones", 30), ("Wells", 60)):
        assert sum(1 for _ in reader.Dataset(jsonld=str(path)).records("layers/" + name)) == count


@pytest.mark.parametrize("ending,write", [(".csv", write_csv), (".parquet", write_parquet)])
@pytest.mark.parametrize("kind", ["Date", "TimestampOffset", "DateOnly", "TimeOnly"])
@pytest.mark.parametrize("empty", [False, True])
def test_coded_dates_can_be_read(tmp_path, ending, write, kind, empty):
    codes = [datetime(2024, 1, day, 6, day, tzinfo=timezone.utc if kind == "TimestampOffset" else None) for day in (1, 2)]
    codes = [{"DateOnly": code.date(), "TimeOnly": code.time()}.get(kind, code) for code in codes]
    rows = [(i, None if empty else codes[i % 2]) for i in range(30)]
    layers = [layer("Plans", [("plan_id", "", "Integer"), ("phase", "", kind, dict(zip(codes, ("One", "Two"))))], rows)]
    mdgen.suggest_fields(layers)
    document = profile.profile_doc("Plans", layers, {}, "014", date(2026, 2, 7), ANSWERS)
    path = tmp_path / ("plans" + ending)
    write(path, ["plan_id", "phase"], rows)
    record = standards.croissant(ANSWERS, document, {"Plans": {"url": path.name, **standards.fingerprint(path)}})
    assert "The labels are in phase codes of Plans." in record["recordSet"][0]["field"][1]["description"]
    reader = pytest.importorskip("mlcroissant")
    (tmp_path / "plans.jsonld").write_text(profile.dumps(record), encoding="utf-8")
    assert sum(1 for _ in reader.Dataset(jsonld=str(tmp_path / "plans.jsonld")).records("layers/Plans")) == 30


@pytest.mark.parametrize("ending,write", [(".csv", write_csv), (".parquet", write_parquet)])
@pytest.mark.parametrize("kind,codes", [("String", {"A": "Alive", "D": "Dead"}), ("Integer", {1: "Alive", 2: "Dead"})])
def test_a_coded_field_that_nobody_filled_in(tmp_path, ending, write, kind, codes):
    rows = [(i, None) for i in range(30)]
    layers = [layer("Trees", [("tree_id", "", "Integer"), ("status", "", kind, codes)], rows)]
    mdgen.suggest_fields(layers)
    document = profile.profile_doc("Trees", layers, {}, "014", date(2026, 2, 7), ANSWERS)
    path = tmp_path / ("trees" + ending)
    write(path, ["tree_id", "status"], rows)
    record = standards.croissant(ANSWERS, document, {"Trees": {"url": path.name, **standards.fingerprint(path)}})
    field = record["recordSet"][0]["field"][1]
    assert "references" not in field and "The labels are in status codes of Trees." in field["description"]
    reader = pytest.importorskip("mlcroissant")
    (tmp_path / "trees.jsonld").write_text(profile.dumps(record), encoding="utf-8")
    assert sum(1 for _ in reader.Dataset(jsonld=str(tmp_path / "trees.jsonld")).records("layers/Trees")) == 30


@pytest.mark.parametrize("ending", [".gpkg", ".geojson", ".zip"])
def test_files_that_the_reader_cannot_open(survey, downloads, ending):
    downloads[TREES]["file"] = "trees" + ending
    assert standards.missing_for_croissant(ANSWERS, survey, downloads) == [(standards.COLUMNS, TREES)]
    assert dataset_of(standards.dcat_ap(ANSWERS, survey, downloads))["dcat:distribution"][0]["dcat:mediaType"]


def test_addresses_are_valid():
    assert standards._iri("https://example.org/100%/a%20b c#x#y") == "https://example.org/100%25/a%20b%20c#x%23y"


def test_large_numbers_and_plain_times_can_be_read(tmp_path):
    first = 10 ** 17
    rows = {"Parcels": [(first + i, f"{i % 12 + 1}:04 PM") for i in range(1, 31)],
            "Leases": [(i, None if i % 7 == 0 else first + 1 + i % 30) for i in range(1, 61)]}
    layers = [layer("Parcels", [("parcel_id", "", "BigInteger"), ("opens", "", "TimeOnly")],
                    [(row[0], time(i % 24)) for i, row in enumerate(rows["Parcels"])]),
              layer("Leases", [("lease_id", "", "Integer"), ("parcel_id", "", "BigInteger")], rows["Leases"])]
    mdgen.suggest_fields(layers)
    document = profile.profile_doc("Parcels", layers, {}, "014", date(2026, 2, 7), ANSWERS)
    document["relationships"] = [{"from": "Leases", "from_field": "parcel_id", "to": "Parcels", "to_field": "parcel_id"}]
    downloads = {}
    for item in layers:
        path = tmp_path / (item["name"] + ".csv")
        write_csv(path, [field["name"] for field in item["fields"]], rows[item["name"]])
        downloads[item["name"]] = {"url": path.name, **standards.fingerprint(path)}
    assert standards.dropped_links(document, downloads) == 1
    reader = pytest.importorskip("mlcroissant")
    path = tmp_path / "parcels.jsonld"
    path.write_text(profile.dumps(standards.croissant(ANSWERS, document, downloads)), encoding="utf-8")
    for name in rows:
        assert sum(1 for _ in reader.Dataset(jsonld=str(path)).records("layers/" + name)) == len(rows[name])


def test_a_missing_code_is_not_listed():
    field = {"name": "a", "type": "Integer", "codes": [{"code": None, "label": "Unknown"}, {"code": 1, "label": "One"}]}
    assert standards._codes("codes/a", field)["data"] == [{"codes/a/code": 1, "codes/a/name": "One"}]


def test_own_files_are_recognized(survey, downloads):
    for document in (standards.dcat_ap(ANSWERS, survey), standards.croissant(ANSWERS, survey, downloads)):
        assert standards.is_own(profile.dumps(document))
    for text in ("{}", "[]", '{"@graph": 1}', '{"description": "%s"}' % standards._CROISSANT_MARK):
        assert not standards.is_own(text)


def test_layers_without_open_fields_are_not_enough(survey, downloads):
    for layer in survey["layers"]:
        for field in layer["fields"]:
            field["personal"] = True
    assert standards.missing_for_croissant(ANSWERS, survey, downloads) == [(standards.FIELDS, None)]


def test_identifiers_are_unique():
    assert standards._slugs(["..", ".", "a."]) == {"..": "item", ".": "item_2", "a.": "a"}
    names = ["A b", "a_b", "A/b", "\u0634\u0627\u0631\u0639", "??"]
    slugs = standards._slugs(names)
    assert len({slug.casefold() for slug in slugs.values()}) == len(names)
    assert slugs["\u0634\u0627\u0631\u0639"] == "\u0634\u0627\u0631\u0639"


@pytest.mark.parametrize("complete", [True, False])
def test_official_dcat_ap_shapes(survey, downloads, complete):
    shapes = os.environ.get("DCAT_AP_SHAPES")
    pyshacl, rdflib = pytest.importorskip("pyshacl"), pytest.importorskip("rdflib")
    if not shapes:
        pytest.skip("Set DCAT_AP_SHAPES to the official SHACL file")
    answers = ANSWERS if complete else {k: v for k, v in ANSWERS.items() if k not in ("dataset_page", "published")}
    text = profile.dumps(standards.dcat_ap(answers, survey, downloads if complete else None))
    graph = rdflib.Graph().parse(data=text, format="json-ld")
    valid, _, report = pyshacl.validate(graph, shacl_graph=rdflib.Graph().parse(shapes, format="turtle"), advanced=True)
    assert valid, report


@pytest.mark.parametrize("case", ["full", "without the personal column", "circle"])
def test_official_croissant_reader(survey, downloads, tmp_path, case):
    reader = pytest.importorskip("mlcroissant")
    if case == "circle":
        link = survey["relationships"][0]
        survey["relationships"].append({"from": link["to"], "from_field": link["to_field"],
                                        "to": link["from"], "to_field": link["from_field"]})
        assert standards.dropped_links(survey, downloads) == 1
    elif case != "full":
        hidden = {field["name"] for layer in survey["layers"] for field in layer["fields"] if field["personal"]}
        assert hidden
        for item in downloads.values():
            path = tmp_path / item["file"]
            with open(path, newline="", encoding="utf-8") as source:
                rows = [{key: row[key] for key in row if key not in hidden} for row in csv.DictReader(source)]
            with open(path, "w", newline="", encoding="utf-8") as output:
                writer = csv.DictWriter(output, rows[0])
                writer.writeheader()
                writer.writerows(rows)
            item.update(standards.fingerprint(path))
    for item in downloads.values():
        # The reader accepts a file beside the record, so nothing is fetched.
        item["url"] = item["file"]
    record = tmp_path / "trees.croissant.jsonld"
    record.write_text(profile.dumps(standards.croissant(ANSWERS, survey, downloads)), encoding="utf-8")
    dataset = reader.Dataset(jsonld=str(record))
    assert not dataset.metadata.ctx.issues.errors
    for table, layer_record in zip(dataset.metadata.record_sets, survey["layers"]):
        # A second read from one Dataset object can fail in mlcroissant 1.1.1, so open the record again.
        assert sum(1 for _ in reader.Dataset(jsonld=str(record)).records(table.uuid)) == layer_record["count"]
