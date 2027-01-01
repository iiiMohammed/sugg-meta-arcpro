# SPDX-License-Identifier: Apache-2.0
"""Describe a finished run in DCAT-AP 3 and Croissant 1.1. Nothing here opens an address."""

import hashlib
import json
import re
from pathlib import PurePath
from urllib.parse import quote

from . import mdgen

_EU = "http://publications.europa.eu/resource/authority/"
_FREQUENCY = {
    "Continual": "CONT", "Daily": "DAILY", "Weekly": "WEEKLY", "Monthly": "MONTHLY", "Quarterly": "QUARTERLY",
    "Annually": "ANNUAL", "As needed": "AS_NEEDED", "Not planned": "NOT_PLANNED",
}
_ACCESS = {"Public": "PUBLIC", "Restricted": "RESTRICTED", "Confidential": "CONFIDENTIAL", "Secret": "NON_PUBLIC"}
# There is no official table from ISO topics to these themes, so only clear matches are listed.
_THEMES = {
    "AGRI": ("Agriculture, fisheries, forestry and food", ("farming",)),
    "ECON": ("Economy and finance", ("economy",)),
    "ENVI": ("Environment", ("biota", "climatologyMeteorologyAtmosphere", "environment", "inlandWaters", "oceans")),
    "HEAL": ("Health", ("health",)),
    "REGI": ("Regions and cities", ("boundaries", "location", "planningCadastre")),
    "SOCI": ("Population and society", ("society",)),
    "TECH": ("Science and technology", ("extraTerrestrial",)),
    "TRAN": ("Transport", ("transportation",)),
}
_TYPES = {
    "SmallInteger": "sc:Integer", "Integer": "sc:Integer", "BigInteger": "sc:Integer", "OID": "sc:Integer",
    "Single": "sc:Float", "Double": "sc:Float", "String": "sc:Text", "GUID": "sc:Text", "Guid": "sc:Text", "GlobalID": "sc:Text",
    "Date": "sc:DateTime", "TimestampOffset": "sc:DateTime", "DateOnly": "sc:Date", "TimeOnly": "sc:Time",
}
_MEDIA = {
    ".csv": "text/csv", ".tsv": "text/tab-separated-values", ".parquet": "application/vnd.apache.parquet",
    ".geojson": "application/geo+json", ".gpkg": "application/geopackage+sqlite3", ".zip": "application/zip",
    ".json": "application/json", ".gml": "application/gml+xml", ".kml": "application/vnd.google-earth.kml+xml",
    ".kmz": "application/vnd.google-earth.kmz",
    ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
}
# The registered name of Parquet is newer than the one that the official Croissant reader knows.
_CROISSANT_MEDIA = {".parquet": "application/x-parquet"}
# The official reader finds a column by its name in these files only.
_COLUMNS = frozenset((".csv", ".tsv", ".parquet"))

PAGE = "Dataset page"
PUBLISHED = "Publication date"
DOWNLOADS = "Download files"
ADDRESS = "Address of the download"
FILE = "File on this computer"
FIELDS = "A download of a layer with fields that are not personal"
COLUMNS = "A CSV, TSV or Parquet file"

_DCAT_CONTEXT = {
    "dcat": "http://www.w3.org/ns/dcat#", "dct": "http://purl.org/dc/terms/", "foaf": "http://xmlns.com/foaf/0.1/",
    "geo": "http://www.opengis.net/ont/geosparql#", "rdfs": "http://www.w3.org/2000/01/rdf-schema#",
    "skos": "http://www.w3.org/2004/02/skos/core#", "spdx": "http://spdx.org/rdf/terms#",
    "vcard": "http://www.w3.org/2006/vcard/ns#", "xsd": "http://www.w3.org/2001/XMLSchema#",
}
# The specification prints http://schema.org/ here. Its own validator accepts only https.
_CROISSANT_CONTEXT = {
    "@language": "en", "@vocab": "https://schema.org/", "sc": "https://schema.org/",
    "cr": "http://mlcommons.org/croissant/", "rai": "http://mlcommons.org/croissant/RAI/",
    "dct": "http://purl.org/dc/terms/", "conformsTo": "dct:conformsTo",
    "data": {"@id": "cr:data", "@type": "@json"}, "examples": {"@id": "cr:examples", "@type": "@json"},
    "dataType": {"@id": "cr:dataType", "@type": "@vocab"},
    **{term: "cr:" + term for term in (
        "annotation arrayShape citeAs column containedIn equivalentProperty excludes extract field fileObject"
        " fileProperty fileSet format includes isArray isLiveDataset jsonPath key md5 parentField path readLines recordSet"
        " references regex repeated replace samplingRate sdVersion separator source subField transform unArchive value"
    ).split()},
}


# Written into both files, so that a run never replaces or removes a file from somewhere else.
_DCAT_MARK = "One map, described with Suggest Metadata for ArcGIS Pro."
_CROISSANT_MARK = "Record written by Suggest Metadata for ArcGIS Pro."


def fingerprint(path, check=lambda: None):
    """Return the facts of a finished download file, without its folder."""
    digest, size = hashlib.sha256(), 0
    with open(path, "rb") as file:
        while block := file.read(1 << 20):
            check()
            digest.update(block)
            size += len(block)
    return {"file": PurePath(path).name, "size": size, "sha256": digest.hexdigest()}


def theme(topic):
    """Return the code and label of the EU theme, or None when no theme clearly fits."""
    return next(((code, label) for code, (label, topics) in _THEMES.items() if topic in topics), None)


def _iri(url):
    address, mark, fragment = re.sub(r"%(?![0-9A-Fa-f]{2})", "%25", url.strip()).partition("#")
    return quote(address + mark + fragment.replace("#", "%23"), safe=":/?#[]@!$&'()*+,;=%~")


def _text(value):
    return {"@value": value, "@language": "en"}


def _typed(kind, value):
    return {"@type": kind, "@value": value}


def _suffix(item):
    return PurePath(item.get("file") or "").suffix.lower()


def _terms(answers):
    """Return a licence address, or the words of the author's own terms."""
    return mdgen.licence_url(answers), (answers.get("licence") or "").strip()


def _use(answers):
    """State the conditions that no licence address carries."""
    text = "AI use: " + (answers.get("ai_use") or mdgen.AI_USE_DEFAULT) + "."
    if answers.get("prohibit_copying") is True:
        text += " Scraping and copying are prohibited."
    return text


def _plausible(box):
    return -180 <= box[0] <= box[2] <= 180 and -90 <= box[1] <= box[3] <= 90


def impossible_extents(profile):
    """Name the layers whose extent is no box on the globe, such as metres declared as degrees."""
    return [layer["name"] for layer in profile["layers"]
            if layer.get("extent_wgs84") and not _plausible(layer["extent_wgs84"])]


def _box(layers):
    boxes = [layer["extent_wgs84"] for layer in layers if layer.get("extent_wgs84") and _plausible(layer["extent_wgs84"])]
    if not boxes:
        return None
    left, bottom = (min(box[i] for box in boxes) for i in (0, 1))
    right, top = (max(box[i] for box in boxes) for i in (2, 3))
    corners = (left, bottom), (right, bottom), (right, top), (left, top), (left, bottom)
    return "POLYGON((" + ", ".join(f"{x} {y}" for x, y in corners) + "))"


def _distribution(name, item, answers):
    address, terms = _terms(answers)
    record = {"@type": "dcat:Distribution", "dct:title": name,
              "dcat:accessURL": {"@id": _iri(item["url"])}, "dcat:downloadURL": {"@id": _iri(item["url"])}}
    if address:
        record["dct:license"] = {"@id": address, "@type": "dct:LicenseDocument"}
    use = _use(answers) if address or not terms else f"{terms}\n{_use(answers)}"
    record["dct:rights"] = {"@type": "dct:RightsStatement", "rdfs:label": _text(use)}
    if item.get("sha256"):
        record["dcat:byteSize"] = _typed("xsd:nonNegativeInteger", str(item["size"]))
        record["spdx:checksum"] = {
            "@type": "spdx:Checksum", "spdx:checksumValue": _typed("xsd:hexBinary", item["sha256"]),
            "spdx:algorithm": {"@id": "spdx:checksumAlgorithm_sha256", "@type": "spdx:ChecksumAlgorithm"}}
    media = _MEDIA.get(_suffix(item))
    if media:
        record["dcat:mediaType"] = {
            "@id": "https://www.iana.org/assignments/media-types/" + media, "@type": "dct:MediaType"}
    return record


def is_own(text):
    """Tell whether one of the two files was written here, by the sentence that each of them carries."""
    record = json.loads(text)
    if not isinstance(record, dict):
        return False
    if record.get("disambiguatingDescription") == _CROISSANT_MARK:
        return True
    parts = record.get("@graph")
    return isinstance(parts, list) and any(
        isinstance(part, dict) and part.get("dct:description") == _text(_DCAT_MARK) for part in parts)


def dcat_ap(answers, profile, downloads=None):
    """Describe the map as the only dataset of a catalogue. Downloads map a layer name to its address and file."""
    page = _iri(answers.get("dataset_page") or "")
    publisher = {"@id": "_:publisher"}
    dataset = {
        "@id": page + ("." if "#" in page else "#") + "dataset" if page else "_:dataset", "@type": "dcat:Dataset",
        "dct:title": _text(answers["title_en"]), "dct:description": _text(answers["purpose_en"]),
        "dct:publisher": publisher,
        "dct:accrualPeriodicity": {
            "@id": _EU + "frequency/" + _FREQUENCY[answers["update_frequency"]], "@type": "dct:Frequency"},
        "dct:accessRights": {
            "@id": _EU + "access-right/" + _ACCESS[answers["classification"]], "@type": "dct:RightsStatement"},
    }
    match = theme(answers.get("topic_category"))
    if match:
        dataset["dcat:theme"] = {"@id": _EU + "data-theme/" + match[0], "@type": "skos:Concept",
                                 "skos:prefLabel": _text(match[1])}
    if answers.get("keywords_en"):
        dataset["dcat:keyword"] = [_text(word) for word in answers["keywords_en"]]
    if answers.get("contact"):
        dataset["dcat:contactPoint"] = {"@type": "vcard:Kind", "vcard:fn": _text(answers["contact"])}
    if answers.get("lineage"):
        dataset["dct:provenance"] = {"@type": "dct:ProvenanceStatement", "rdfs:label": _text(answers["lineage"])}
    if page:
        dataset["dcat:landingPage"] = {"@id": page, "@type": "foaf:Document"}
    if answers.get("published"):
        dataset["dct:issued"] = _typed("xsd:date", answers["published"])
    if answers.get("version"):
        dataset["dcat:version"] = answers["version"]
    box = _box(profile["layers"])
    if box:
        dataset["dct:spatial"] = {"@type": "dct:Location", "dcat:bbox": _typed("geo:wktLiteral", box)}
    if profile.get("time_span"):
        start, end = (_typed("xsd:date", day[:10]) for day in profile["time_span"])
        dataset["dct:temporal"] = {"@type": "dct:PeriodOfTime", "dcat:startDate": start, "dcat:endDate": end}
    entries = [_distribution(layer["name"], downloads[layer["name"]], answers) for layer in profile["layers"]
               if (downloads or {}).get(layer["name"], {}).get("url")]
    if entries:
        dataset["dcat:distribution"] = entries
    catalogue = {
        "@id": "_:catalogue", "@type": "dcat:Catalog", "dct:title": _text("Catalogue of " + answers["title_en"]),
        "dct:description": _text(_DCAT_MARK),
        "dct:publisher": publisher, "dcat:dataset": {"@id": dataset["@id"]},
        "dct:language": {"@id": _EU + "language/ENG", "@type": "dct:LinguisticSystem"},
    }
    agent = {"@id": "_:publisher", "@type": "foaf:Agent", "foaf:name": _text(answers["owner"])}
    return {"@context": dict(_DCAT_CONTEXT), "@graph": [catalogue, agent, dataset]}


def _readable(layer):
    """Tell whether a reader can load any column. A personal column should not be in the download."""
    return any(field["type"] in _TYPES and field.get("personal") is False for field in layer["fields"])


def missing_for_croissant(answers, profile, downloads=None):
    """Pair each form entry that Croissant still needs with its layer, or with None when it is not about one layer."""
    absent = [(label, None) for key, label in (("dataset_page", PAGE), ("published", PUBLISHED)) if not answers.get(key)]
    started = [(layer["name"], downloads[layer["name"]]) for layer in profile["layers"]
               if any((downloads or {}).get(layer["name"], {}).values())]
    if not started:
        absent.append((DOWNLOADS, None))
    elif not any(_readable(layer) for layer in profile["layers"] if layer["name"] in dict(started)):
        absent.append((FIELDS, None))
    for name, item in started:
        if not item.get("url"):
            absent.append((ADDRESS, name))
        if not item.get("sha256"):
            absent.append((FILE, name))
        elif _suffix(item) not in _COLUMNS:
            absent.append((COLUMNS, name))
    return absent


def _slugs(names):
    """Give every name an identifier that is safe in an address and used once."""
    result, used = {}, set()
    for name in names:
        base = slug = re.sub(r"[^\w.-]+", "_", name).strip("._") or "item"
        number = 1
        while slug.casefold() in used:
            number += 1
            slug = f"{base}_{number}"
        used.add(slug.casefold())
        result[name] = slug
    return result


def _sentence(entry, text):
    return " ".join(filter(None, (entry.get("description"), text)))


def _reference(field_id):
    """The specification prints a bare @id, which its own reader refuses. Its example records use this form."""
    return {"field": {"@id": field_id}}


def _codes(root, field):
    """List the coded values of a field once, so that a reader can look up each label."""
    entries = [entry for entry in field.get("codes") or [] if entry["label"] is not None and entry["code"] is not None]
    if not entries:
        return None
    code, label = root + "/code", root + "/name"
    return {
        "@type": "cr:RecordSet", "@id": root, "name": field["name"] + " codes", "dataType": "sc:Enumeration",
        "key": {"@id": code},
        "field": [{"@type": "cr:Field", "@id": code, "name": "code", "dataType": _TYPES[field["type"]]},
                  {"@type": "cr:Field", "@id": label, "name": "name", "dataType": "sc:Text"}],
        "data": [{code: entry["code"], label: entry["label"]} for entry in entries],
    }


def _joinable(field, other, items):
    """Tell whether the official reader can match two columns.

    An empty column has no type that it can match. It reads a whole number as a float when the column has gaps, so
    neighbouring 64-bit numbers become equal. Smaller numbers always match. It guesses the types in CSV and TSV files, so a text column of digits turns into numbers and
    matches no text. Only Parquet keeps the type. Dates are text in a code list and can be real dates in the file.
    """
    kinds = [_TYPES[each["type"]].replace("Float", "Integer") for each in (field, other)]
    if kinds[0] != kinds[1] or any(each.get("personal") is not False or each.get("filled") == 0
                                    or each["type"] == "BigInteger" for each in (field, other)):
        return False
    return kinds[0] == "sc:Integer" or kinds[0] == "sc:Text" and all(_suffix(item) == ".parquet" for item in items)


def _links(profile, layers, downloads):
    """Split the links between the given layers into those that Croissant can hold and the rest.

    A field can refer to one place only, and its code list comes first. The official reader cannot read tables that
    refer to each other in a circle, so the link that would close one is left out.
    """
    fields = {(layer["name"], field["name"]): field for layer in layers if _readable(layer)
              for field in layer["fields"] if field["type"] in _TYPES}
    taken = {key for key, field in fields.items() if field.get("personal") is False and _codes("", field)}
    kept, dropped, onward = [], [], {}
    for link in profile.get("relationships") or []:
        source, target = link["from"], link["to"]
        start, end = (source, link["from_field"]), (target, link["to_field"])
        if start not in fields or end not in fields:
            continue
        reached, waiting = set(), [target]
        while waiting:
            table = waiting.pop()
            if table not in reached:
                reached.add(table)
                waiting.extend(onward.get(table, ()))
        if (source in reached or start in taken
                or not _joinable(fields[start], fields[end], (downloads[source], downloads[target]))):
            dropped.append(link)
        else:
            taken.add(start)
            onward.setdefault(source, set()).add(target)
            kept.append(link)
    return kept, dropped


def dropped_links(profile, downloads):
    """Count the links between downloaded layers that the Croissant file gives in words only."""
    layers = [layer for layer in profile["layers"] if downloads.get(layer["name"], {}).get("url")]
    return len(_links(profile, layers, downloads)[1])


def croissant(answers, profile, downloads):
    """Describe every layer that has a download. Call missing_for_croissant first."""
    absent = missing_for_croissant(answers, profile, downloads)
    if absent:
        raise ValueError("Croissant needs: " + ", ".join(label for label, _ in absent))
    layers = [layer for layer in profile["layers"] if downloads.get(layer["name"], {}).get("url")]
    slugs = _slugs([layer["name"] for layer in layers])
    ids, files, tables, lists, by_id = {}, [], [], [], {}
    for layer in layers:
        name, slug = layer["name"], slugs[layer["name"]]
        item = downloads[name]
        file_id = "files/" + slug
        files.append({
            "@type": "cr:FileObject", "@id": file_id, "name": item["file"], "contentUrl": _iri(item["url"]),
            "contentSize": f"{item['size']} B", "encodingFormat": _CROISSANT_MEDIA.get(_suffix(item)) or _MEDIA[_suffix(item)], "sha256": item["sha256"]})
        columns = [field for field in layer["fields"] if field["type"] in _TYPES]
        own = _slugs([field["name"] for field in columns])
        fields = []
        for field in columns:
            key = f"layers/{slug}/{own[field['name']]}"
            ids[name, field["name"]] = key
            text, unit = field["meaning"]["text"], field["meaning"]["unit"]
            entry = {"@type": "cr:Field", "@id": key, "name": field["name"], "dataType": _TYPES[field["type"]]}
            if field["type"] == "TimeOnly" and _suffix(item) != ".parquet":
                entry["dataType"] = "sc:Text"  # The official reader stops at any time that is not written as 15:04:05.
            if field.get("personal") is False:
                # Naming a personal column as a source would stop a reader when the download lacks it, as it should.
                entry["source"] = {"fileObject": {"@id": file_id}, "extract": {"column": field["name"]}}
            described = " ".join(filter(None, (text and text.rstrip(".") + ".", unit and f"Unit: {unit}.")))
            if described:
                entry["description"] = described
            listed = None if field.get("personal", True) else _codes(f"codes/{slug}/{own[field['name']]}", field)
            if listed:
                listed["name"] += " of " + name
                lists.append(listed)
                if _joinable(field, field, [item]):
                    entry["references"] = _reference(listed["key"]["@id"])
                else:
                    entry["description"] = _sentence(entry, f"The labels are in {listed['name']}.")
            by_id[key] = entry
            fields.append(entry)
        if not _readable(layer):
            continue
        table = {"@type": "cr:RecordSet", "@id": "layers/" + slug, "name": name, "field": fields}
        keys = [{"@id": ids[name, field["name"]]} for field in columns if field.get("key")]
        if keys:
            table["key"] = keys[0]
        tables.append(table)
    kept, dropped = _links(profile, layers, downloads)
    for link in kept:
        by_id[ids[link["from"], link["from_field"]]]["references"] = _reference(ids[link["to"], link["to_field"]])
    for link in dropped:
        entry = by_id[ids[link["from"], link["from_field"]]]
        entry["description"] = _sentence(entry, f"Refers to {link['to_field']} in {link['to']}.")
    address, terms = _terms(answers)
    record = {
        "@context": dict(_CROISSANT_CONTEXT), "@type": "sc:Dataset", "conformsTo": "http://mlcommons.org/croissant/1.1",
        "name": answers["title_en"], "description": answers["purpose_en"], "url": _iri(answers["dataset_page"]),
        "license": address or {"@type": "sc:CreativeWork", "name": "Terms of use", "description": terms},
        "creator": {"@type": "sc:Organization", "name": answers["owner"]}, "datePublished": answers["published"],
        "usageInfo": {"@type": "sc:CreativeWork", "name": "Conditions of use", "description": _use(answers)},
        "disambiguatingDescription": _CROISSANT_MARK,
        "distribution": files, "recordSet": tables + lists,
    }
    if answers.get("keywords_en"):
        record["keywords"] = list(answers["keywords_en"])
    if answers.get("version"):
        record["version"] = answers["version"]
    return record
