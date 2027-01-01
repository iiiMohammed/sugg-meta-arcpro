# SPDX-License-Identifier: Apache-2.0
"""Download small samples of open GIS data into one frozen snapshot outside the repository.

Development tool only. It needs network access, pyogrio and pyarrow. The toolbox and
score.py use neither. Rebuilding produces a new snapshot because publishers change data.
"""
import argparse
import csv
import glob
import gzip
import hashlib
import io
import json
import math
import os
import re
import tarfile
import tempfile
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
import zipfile
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent
MAX_ROWS = 300
MAX_READ = 200_000
MAX_BYTES = 40_000_000
csv.field_size_limit(MAX_BYTES)  # Some exports hold a whole polygon in one cell.
ESRI = {"esriFieldType" + key: key for key in (
    "SmallInteger", "Integer", "BigInteger", "Single", "Double", "String", "Date", "DateOnly",
    "TimeOnly", "TimestampOffset")}
OGR = {"OFTInteger": "Integer", "OFTInteger64": "BigInteger", "OFTReal": "Double", "OFTString": "String",
       "OFTDate": "Date", "OFTDateTime": "Date"}
# The same columns that metadata_author.readers leaves out of a field dictionary.
SYSTEM = {"shape_length", "shape_area", "shape__length", "shape__area", "shape", "objectid", "fid", "globalid",
          "st_length(shape)", "st_area(shape)"}


def fetch(url, data=None, limit=MAX_BYTES, headers=None):
    request = urllib.request.Request(url, data=data, headers={"User-Agent": "open-data-benchmark"} | (headers or {}))
    with urllib.request.urlopen(request, timeout=60) as response:
        body = response.read(limit + 1)
    if len(body) > limit:
        raise ValueError(f"The download is larger than {limit} bytes.")
    return body


def spread(rows, limit=MAX_ROWS):
    """Take evenly spaced records so that a sample covers the whole file, not only its start."""
    if len(rows) <= limit:
        return list(rows)
    return [rows[i * len(rows) // limit] for i in range(limit)]


def column_name(text):
    """ArcGIS replaces characters that a field name cannot hold."""
    return re.sub(r"\W", "_", text)


def field(name, kind, alias="", domain=None):
    return {"name": name, "alias": alias or name, "type": kind, "domain": domain or []}


def table(name, fields, rows, total, geometry="table", crs="", extent=None):
    return {"name": name, "geometry": geometry, "crs": crs, "extent_wgs84": extent, "source_rows": total,
            "fields": fields, "rows": [list(row) for row in rows]}


# ArcGIS REST services

def esri(source, item):
    base = f"{source['url']}/{item['layer']}"
    info = json.loads(fetch(base + "?f=json"))
    fields = [f for f in info["fields"] if f["type"] in ESRI and f["name"].casefold() not in SYSTEM]
    query = {"where": "1=1", "f": "json"}

    def ask(**extra):
        body = urllib.parse.urlencode(query | extra).encode()
        answer = json.loads(fetch(base + "/query", data=body))
        if "error" in answer:
            raise ValueError(answer["error"].get("message", "query failed"))
        return answer

    ids = sorted(ask(returnIdsOnly="true").get("objectIds") or [])
    chosen = spread(ids)
    records = []
    for start in range(0, len(chosen), 100):
        part = ask(objectIds=",".join(map(str, chosen[start:start + 100])), returnGeometry="false",
                   outFields=",".join(f["name"] for f in fields))
        records += [f["attributes"] for f in part["features"]]
    labels = {f["name"]: [[c["code"], c["name"]] for c in (f.get("domain") or {}).get("codedValues") or []]
              for f in fields}
    # A subtype field and its overrides supply labels in the same way as a domain.
    for kind in info.get("types") or []:
        name = next((f["name"] for f in fields if f["name"].casefold() == (info["typeIdField"] or "").casefold()), "")
        if name and all(code != kind["id"] for code, _ in labels[name]):
            labels[name].append([kind["id"], kind["name"]])
        for column, domain in (kind.get("domains") or {}).items():
            for choice in domain.get("codedValues") or []:
                if column in labels and all(choice["code"] != code for code, _ in labels[column]):
                    labels[column].append([choice["code"], choice["name"]])
    columns = [field(f["name"], ESRI[f["type"]], f.get("alias"), labels[f["name"]]) for f in fields]

    def value(record, column):
        raw = record.get(column["name"])
        if raw is not None and column["type"] == "Date" and isinstance(raw, (int, float)):
            return (datetime(1970, 1, 1) + timedelta(milliseconds=raw)).isoformat()
        return raw

    kinds = {"esriGeometryPoint": "points", "esriGeometryMultipoint": "points",
             "esriGeometryPolyline": "lines", "esriGeometryPolygon": "polygons"}
    reference = (info.get("extent") or {}).get("spatialReference") or {}
    code = reference.get("latestWkid") or reference.get("wkid")
    return table(item["name"], columns, [[value(r, c) for c in columns] for r in records], len(ids),
                 kinds.get(info.get("geometryType"), "table"), f"WKID {code}" if code else "")


# Files read by GDAL: shapefiles and file geodatabases

def _geodatabase_labels(path, layer):
    """GDAL does not expose domains through pyogrio, so read the geodatabase catalogue itself."""
    import pyogrio

    meta, _, _, data = pyogrio.raw.read(path, layer="GDB_Items", read_geometry=False)
    names = list(meta["fields"])
    items = dict(zip(data[names.index("Name")], data[names.index("Definition")]))
    domains = {}
    for name, text in items.items():
        if text and "CodedValueDomain" in text[:300]:
            root = ET.fromstring(text)
            domains[name] = [[_code(c.find("Code")), c.findtext("Name")] for c in root.iter("CodedValue")]
    result = {}
    root = ET.fromstring(items[layer])
    for info in root.iter("GPFieldInfoEx"):
        domain = info.findtext("DomainName") or ""
        result[info.findtext("Name")] = (info.findtext("AliasName"), info.findtext("FieldType"),
                                         domains.get(domain, []))
    subtype = root.findtext("SubtypeFieldName")
    if subtype in result:
        alias, kind, choices = result[subtype]
        choices = choices or [[int(s.findtext("SubtypeCode")), s.findtext("SubtypeName")]
                              for s in root.iter("Subtype")]
        result[subtype] = (alias, kind, choices)
        for entry in root.iter("SubtypeFieldInfo"):
            name, domain = entry.findtext("FieldName"), entry.findtext("DomainName")
            if name in result and domain in domains:
                known = result[name][2]
                known += [c for c in domains[domain] if c not in known]
    return result


def _code(node):
    kind = next((v for k, v in node.attrib.items() if k.endswith("type")), "")
    if "string" in kind:
        return node.text
    number = float(node.text)
    return int(number) if number == int(number) else number


def ogr(source, item, folder):
    import pyogrio

    suffix = item.get("suffix", source.get("suffix", ".shp"))
    path = glob.glob(f"{folder}/**/*{suffix}", recursive=True)[0]
    layer = item.get("layer")
    details = pyogrio.read_info(path, layer=layer, force_total_bounds=True)
    meta, _, _, data = pyogrio.raw.read(path, layer=layer, read_geometry=False, max_features=MAX_READ,
                                        datetime_as_string=True)
    labels = _geodatabase_labels(path, layer) if suffix == ".gdb" else {}
    columns, series = [], []
    for name, kind, values in zip(meta["fields"], meta["ogr_types"], data):
        alias, esri_type, domain = labels.get(name, ("", "", []))
        if kind not in OGR or name.casefold() in SYSTEM or esri_type in ("esriFieldTypeGlobalID", "esriFieldTypeGUID"):
            continue
        columns.append(field(name, ESRI.get(esri_type, OGR[kind]), alias, domain))
        series.append(values.tolist())
    geometry = str(details["geometry_type"] or "")
    kind = next((word for key, word in (("Point", "points"), ("Line", "lines"), ("Polygon", "polygons"))
                 if key in geometry), "table")
    # GDAL's Python reader drops measures, so an M axis is not reported here.
    axes = "Z" if geometry.endswith(" Z") else ""
    bounds = details.get("total_bounds")
    crs = str(details["crs"] or "")
    geographic = crs in ("EPSG:4326", "EPSG:4269") and bounds is not None and all(map(math.isfinite, bounds))
    rows = list(zip(*series))
    return table(item["name"], columns, spread(rows), int(details["features"]), kind + (f" ({axes})" if axes else ""),
                 crs if len(crs) < 40 else "Custom", [round(float(v), 6) for v in bounds] if geographic else None)


# Delimited text

def _typed(values):
    """Choose the narrowest type that preserves every value, including leading zeros."""
    filled = [v for v in values if v != ""]
    if filled and all(re.fullmatch(r"-?(?:0|[1-9]\d*)", v) for v in filled):
        kind = "Integer" if all(abs(int(v)) < 2**31 for v in filled) else "BigInteger"
        return kind, [int(v) if v != "" else None for v in values]
    if filled and all(re.fullmatch(r"-?(?:0|[1-9]\d*)?(?:\.\d+)?(?:[eE][-+]?\d+)?", v.strip()) and v.strip()
                      and not re.fullmatch(r"0\d+", v.strip()) for v in filled):
        return "Double", [float(v) if v.strip() else None for v in values]
    return "String", [v if v != "" else None for v in values]


def delimited(source, item, body):
    text = body.decode(item.get("encoding", "utf-8-sig"))
    if "fixed" in item:
        header = [name for name, _, _ in item["fixed"]]
        rows = [[line[a - 1:b].strip() for _, a, b in item["fixed"]] for line in text.splitlines()]
    else:
        reader = csv.reader(io.StringIO(text), delimiter=item.get("delimiter", ","))
        header = item.get("header") or [name.strip() for name in next(reader)]
        rows = [row for row in reader if len(row) == len(header)]
    total = len(rows)
    rows = spread(rows)
    columns, series = [], []
    for index, name in enumerate(header):
        if name in item.get("skip", ()):
            continue
        values = [row[index] for row in rows]
        pattern = item.get("dates", {}).get(name)
        if pattern:
            kind = "Date"
            typed = [_moment(v, pattern) if v else None for v in values]
        elif name in item.get("text", ()):
            kind, typed = "String", [v or None for v in values]
        else:
            kind, typed = _typed(values)
        columns.append(field(column_name(name), kind))
        series.append(typed)
    return table(item["name"], columns, zip(*series), total, item.get("geometry", "table"),
                 "WGS 84 (WKID 4326)" if item.get("geometry") else "")


def _moment(text, pattern):
    value = datetime.fromisoformat(text) if pattern == "iso" else datetime.strptime(text, pattern)
    return (value.astimezone(UTC).replace(tzinfo=None) if value.tzinfo else value).isoformat()


# Parquet on public object storage

def _dig(record, path):
    """Follow a dotted path through nested records, map entries and list positions."""
    for part in path.split("."):
        if record is None:
            return None
        if isinstance(record, list):
            if part.isdigit():
                record = record[int(part)] if int(part) < len(record) else None
            else:
                record = next((v for k, v in record if k == part), None)
        else:
            record = record.get(part)
    return record


def parquet(source, item):
    import pyarrow as pa
    import pyarrow.dataset as ds
    from pyarrow import fs

    store = fs.S3FileSystem(region=source["region"], anonymous=True, connect_timeout=15, request_timeout=60,
                            proxy_options=os.environ.get("HTTPS_PROXY"))
    data = ds.dataset(source["bucket"] + "/" + item["path"], filesystem=store, format="parquet")
    condition = None
    if "bbox" in item:
        west, south, east, north = item["bbox"]
        condition = ((ds.field("bbox", "xmin") > west) & (ds.field("bbox", "xmax") < east)
                     & (ds.field("bbox", "ymin") > south) & (ds.field("bbox", "ymax") < north))
    for key, wanted in item.get("where", {}).items():
        extra = ds.field(key) == wanted
        condition = extra if condition is None else condition & extra
    names = sorted({path.split(".")[0] for path in item["columns"].values()})
    records = data.head(item.get("read", 3000), columns=names, filter=condition).to_pylist()
    types = {}
    for name, path in item["columns"].items():
        values = [v for v in (_dig(r, path) for r in records) if v is not None]
        kind = pa.infer_type(values) if values else pa.string()
        types[name] = ("Date" if pa.types.is_temporal(kind) else "Double" if pa.types.is_floating(kind)
                       else "SmallInteger" if pa.types.is_boolean(kind)
                       else "BigInteger" if pa.types.is_integer(kind) and max(map(abs, values)) >= 2**31
                       else "Integer" if pa.types.is_integer(kind) else "String")

    def value(record, name):
        raw = _dig(record, item["columns"][name])
        if isinstance(raw, bool):
            return int(raw)
        if isinstance(raw, (list, dict)):
            return "; ".join(map(str, raw)) or None
        if isinstance(raw, (datetime, date)):
            return raw.replace(tzinfo=None).isoformat() if isinstance(raw, datetime) else raw.isoformat()
        return raw

    rows = [[value(r, name) for name in types] for r in spread(records)]
    return table(item["name"], [field(n, k) for n, k in types.items()], rows, len(records),
                 item.get("geometry", "table"), "WGS 84 (WKID 4326)" if item.get("geometry") else "",
                 item.get("bbox"))


def listing(source, item, body):
    """A JSON array of flat records. Nested values are left out."""
    records = json.loads(body)
    names = list(dict.fromkeys(k for r in records for k, v in r.items() if not isinstance(v, (list, dict))))
    kinds = {n: "Integer" if all(isinstance(r.get(n), int) for r in records if r.get(n) is not None) else "String"
             for n in names}
    rows = [[r.get(n) for n in names] for r in spread(records)]
    return table(item["name"], [field(column_name(n), kinds[n]) for n in names], rows, len(records))


# Published values that identify people are replaced before anything is stored.
_GIVEN = ("Alex", "Sam", "Robin", "Kim", "Noor", "Jordan", "Dana", "Lee")
_FAMILY = ("Example", "Sample", "Tester", "Placeholder", "Demo")


def disguise(kind, value):
    if value is None or not str(value).strip():
        return value
    seed = int(hashlib.sha256(str(value).encode()).hexdigest(), 16)
    first, last = _GIVEN[seed % len(_GIVEN)], _FAMILY[seed // 8 % len(_FAMILY)]
    return {
        "name": f"{first} {last}", "given": first, "family": last, "login": f"{first.lower()}_{seed % 997}",
        "email": f"{first.lower()}.{last.lower()}{seed % 97}@example.org",
        "phone": f"+1 202 555 01{seed % 100:02d}", "address": f"{seed % 900 + 100} Example Street",
        "website": f"https://example.org/{seed % 9973}", "text": "Free text removed from the sample", "id": f"ID-{seed % 100000:05d}",
    }[kind]


def protect(layer, item):
    rules = item.get("disguise", {})
    unknown = set(rules) - {f["name"] for f in layer["fields"]}
    if unknown:
        raise ValueError(f"No such fields to disguise: {sorted(unknown)}")
    for position, column in enumerate(layer["fields"]):
        kind = rules.get(column["name"])
        if kind:
            for row in layer["rows"]:
                row[position] = disguise(kind, row[position])
    return layer


def unpack(body, url, folder):
    if url.endswith(".zip"):
        with zipfile.ZipFile(io.BytesIO(body)) as archive:
            archive.extractall(folder)
    elif url.endswith(".tgz"):
        with tarfile.open(fileobj=io.BytesIO(body)) as archive:
            archive.extractall(folder, filter="data")
    elif url.endswith("json"):
        (Path(folder) / "download.geojson").write_bytes(body)


def collect(source):
    layers, problems, digest = [], [], None
    with tempfile.TemporaryDirectory() as folder:
        try:
            body = None
            if source["reader"] in ("ogr", "delimited", "listing"):
                limit = source.get("first_bytes")
                headers = {"Range": f"bytes=0-{limit - 1}"} if limit else None
                body = fetch(source["url"], headers=headers)
                digest = hashlib.sha256(body).hexdigest()
                unpack(body, source["url"], folder)
                if source["url"].endswith(".gz"):
                    # A partial gzip stream still yields every complete line before the cut.
                    stream, body = gzip.GzipFile(fileobj=io.BytesIO(body)), b""
                    try:
                        while chunk := stream.read(65536):
                            body += chunk
                    except EOFError:
                        body = body.rpartition(b"\n")[0]
        except Exception as error:  # noqa: BLE001 - one unavailable publisher must not stop the rest
            return source["id"], digest, [], [f"{source['id']}: {type(error).__name__}: {error}"]
        for item in source["layers"]:
            try:
                if source["reader"] == "esri":
                    layer = esri(source, item)
                elif source["reader"] == "ogr":
                    layer = ogr(source, item, folder)
                elif source["reader"] == "parquet":
                    layer = parquet(source, item)
                else:
                    content = (Path(folder) / item["member"]).read_bytes() if "member" in item else body
                    layer = (listing if source["reader"] == "listing" else delimited)(source, item, content)
                layers.append(protect(layer, item))
            except Exception as error:  # noqa: BLE001
                problems.append(f"{source['id']}/{item['name']}: {type(error).__name__}: {error}")
    return source["id"], digest, layers, problems


def write_snapshot(results, target):
    """Store sorted members with fixed timestamps so equal content gives an equal digest."""
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for identifier, digest, layers, _ in sorted(results):
            if layers:
                text = json.dumps({"source": identifier, "download_sha256": digest, "layers": layers},
                                  ensure_ascii=False, sort_keys=True, allow_nan=False)
                archive.writestr(zipfile.ZipInfo(f"{identifier}.json", (1980, 1, 1, 0, 0, 0)), text,
                                 compress_type=zipfile.ZIP_DEFLATED)
    return hashlib.sha256(Path(target).read_bytes()).hexdigest()


def stored(path, wanted):
    """Read the samples of an earlier snapshot in the form that collect returns."""
    with zipfile.ZipFile(path) as archive:
        documents = [json.loads(archive.read(name)) for name in archive.namelist()]
    return [(d["source"], d["download_sha256"], d["layers"], []) for d in documents if d["source"] in wanted]


def clean(results):
    """JSON has no NaN. GDAL reports a missing number that way."""
    for _, _, layers, _ in results:
        for layer in layers:
            for row in layer["rows"]:
                row[:] = [None if isinstance(v, float) and not math.isfinite(v) else v for v in row]
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path, help="ZIP to create, outside the repository")
    parser.add_argument("--only", nargs="*", help="Collect only these source identifiers")
    parser.add_argument("--extend", type=Path, metavar="OLD",
                        help="Keep the samples in this snapshot and collect only the sources it lacks")
    options = parser.parse_args()
    sources = json.loads((HERE / "sources.json").read_text(encoding="utf-8"))["sources"]
    if options.only:
        sources = [s for s in sources if s["id"] in options.only]
    kept = stored(options.extend, {s["id"] for s in sources}) if options.extend else []
    sources = [s for s in sources if s["id"] not in {identifier for identifier, *_ in kept}]
    with ThreadPoolExecutor(8) as pool:
        results = kept + clean(list(pool.map(collect, sources)))
    digest = write_snapshot(results, options.snapshot)
    for identifier, _, layers, problems in results:
        for layer in layers:
            print(f"{identifier}/{layer['name']}: {len(layer['rows'])} of {layer['source_rows']} rows, "
                  f"{len(layer['fields'])} fields, {layer['geometry']}")
        for problem in problems:
            print("FAILED", problem)
    print("sha256", digest)
    return 1 if any(problems for *_, problems in results) else 0


if __name__ == "__main__":
    raise SystemExit(main())
