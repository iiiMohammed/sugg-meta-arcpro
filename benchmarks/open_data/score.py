# SPDX-License-Identifier: Apache-2.0
"""Run the metadata engine on the frozen open data snapshot and score its answers.

Uses the standard library and the toolbox only. No network or ArcPy is needed.
"""
import argparse
import hashlib
import json
import re
import sys
import zipfile
from collections import defaultdict
from datetime import date, datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "src"))

from metadata_author import mdgen, profile  # noqa: E402

CHECKS = {
    "runs": "The layer is profiled and serialized",
    "personal_hidden": "Values that identify people stay out of every output",
    "public_visible": "Ordinary fields are not hidden as personal",
    "has_meaning": "A filled field has a meaning that adds to its name",
    "right_meaning": "The meaning agrees with the publisher's documentation",
    "right_unit": "A measured field has its documented unit and no other field is given one",
    "date_role": "Created, revised and validity dates are recognized",
    "missing_marker": "Markers such as -999 stay out of ranges and values",
    "codes_kept": "Stored codes are kept beside their labels",
    "key_found": "The field or fields that identify a record are marked",
    "in_description": "The field appears in the layer description",
    "relationship": "Links between tables are stated",
}
ANSWERS = {
    "title_en": "Benchmark", "purpose_en": "Compare suggested metadata with documented fields",
    "owner": "Benchmark", "update_frequency": "Not planned", "classification": "Public",
    "topic_category": "location", "licence": "See sources.json",
}
_CALENDAR = {"Date": datetime.fromisoformat, "DateOnly": date.fromisoformat}


def load(path):
    """Return (source id, layers) pairs."""
    with zipfile.ZipFile(path) as archive:
        for name in sorted(archive.namelist()):
            document = json.loads(archive.read(name))
            yield document["source"], document["layers"]


def analyse(layers):
    """Do what the toolbox does after ArcPy has supplied the schema and the rows."""
    results = []
    for layer in layers:
        convert = [_CALENDAR.get(f["type"]) for f in layer["fields"]]
        rows = (tuple(change(v) if change and v is not None else v for change, v in zip(convert, row))
                for row in layer["rows"])
        schema = [(f["name"], f["alias"], f["type"], {code: label for code, label in f["domain"]})
                  for f in layer["fields"]]
        results.append({
            "name": layer["name"], "geometry": layer["geometry"], "count": len(layer["rows"]),
            "crs": layer["crs"], "extent_wgs84": layer["extent_wgs84"], "empty_shapes": 0, "multipart": None,
            "filtered": False, "joined": False, "geometry_check": None, "geometry_problems": None, "notes": [],
            "fields": mdgen.profile(schema, rows)})
    mdgen.suggest_fields(results)
    document = json.loads(profile.dumps(profile.profile_doc(
        "Benchmark", results, {}, "benchmark", date(2000, 1, 1), ANSWERS)))
    texts = {layer["name"]: mdgen.layer_text(ANSWERS, layer)["description"] for layer in results}
    texts[""] = mdgen.description(ANSWERS, results)
    return results, document, texts


# These adapters say where the benchmark looks for each answer. Extend them when format 1 gains
# a property for codes, keys or relationships.

def kept_codes(field):
    """Map each stored code to its label, from entries such as {"code": 1, "label": "Open", "count": 3}."""
    return {str(entry["code"]): str(entry["label"]) for entry in field.get("codes") or []}


def is_key(field):
    return bool(field.get("key")) or field.get("suggested", {}).get("role") == "identifier"


def stated_links(document):
    return {(r.get("from"), r.get("from_field"), r.get("to"), r.get("to_field"))
            for r in document.get("relationships") or []}


def _plain(text):
    return re.sub(r"[\W_]+", "", str(text)).casefold()


def _shown(field):
    return [*(field.get("range") or []), *(value for value, _ in field.get("values") or [])]


def _is_marker(value, marker):
    return str(value).startswith(marker) if isinstance(marker, str) else value == marker


def examine(source, layers, expected, links):
    """Yield (check, item, passed) for every question about one source."""
    results, document, texts = analyse(layers)
    published = json.dumps(document, ensure_ascii=False) + "\n".join(texts.values())
    for layer, measured, record in zip(layers, results, document["layers"]):
        path = f"{source}/{layer['name']}"
        gold = expected[path]
        personal, either = set(gold.get("personal", ())), set(gold.get("either", ()))
        yield "runs", path, True
        fields = {f["name"]: f for f in record["fields"]}
        for index, column in enumerate(layer["fields"]):
            name = column["name"]
            field = fields[name]
            item = f"{path}/{name}"
            if not field["filled"]:
                continue
            values = {str(row[index]) for row in layer["rows"] if row[index] is not None}
            if name in personal:
                leaked = any(len(v) > 4 and v in published for v in values)
                yield "personal_hidden", item, field["personal"] and not leaked
            elif name not in either:
                yield "public_visible", item, not field["personal"]
            meaning = mdgen.meaning_basis(ANSWERS, layer["name"], field)[0]
            unit = field.get("suggested", {}).get("unit", "")
            yield "has_meaning", item, bool(meaning) and _plain(meaning) != _plain(name)
            if name in gold.get("meaning", {}):
                yield "right_meaning", item, bool(re.search(gold["meaning"][name], meaning, re.IGNORECASE))
            accepted = {u.casefold() for u in gold.get("units", {}).get(name, "").split("|") if u}
            if accepted or unit:
                yield "right_unit", item, unit.casefold() in accepted
            if name in gold.get("dates", {}):
                yield "date_role", item, field.get("suggested", {}).get("role") == gold["dates"][name]
            for marker in gold.get("missing", {}).get(name, ()):
                yield "missing_marker", item, not any(_is_marker(v, marker) for v in _shown(field))
            used = {str(code): str(label) for code, label in column["domain"]
                    if str(code) in values and str(code) != str(label)}
            if used and name not in personal | either:
                yield "codes_kept", item, used.items() <= kept_codes(field).items()
            yield "in_description", item, bool(
                re.search(rf">\n?{re.escape(name)}</td>", texts[layer["name"]]))
        if gold["key"]:
            yield "key_found", path, all(is_key(fields[name]) for name in gold["key"])
    stated = stated_links(document)
    for link in links:
        if link["source"] == source:
            parts = tuple(link[k] for k in ("from", "from_field", "to", "to_field"))
            yield "relationship", f"{source}: {parts[0]}.{parts[1]} to {parts[2]}.{parts[3]}", parts in stated


def mistakes(snapshot, expected):
    """Report expectations that the snapshot cannot test, so typing errors never pass silently."""
    found = []
    known = {}
    for source, layers in snapshot:
        for layer in layers:
            known[f"{source}/{layer['name']}"] = layer
    for path in sorted(known.keys() ^ expected["layers"].keys()):
        found.append(f"{path}: present in only one of the snapshot and expected.json")
    for path, gold in expected["layers"].items():
        if path not in known:
            continue
        names = [f["name"] for f in known[path]["fields"]]
        listed = [*gold.get("personal", ()), *gold.get("either", ()), *gold["key"], *gold.get("units", {}),
                  *gold.get("dates", {}), *gold.get("missing", {}), *gold.get("meaning", {})]
        found += [f"{path}/{name}: no such field" for name in listed if name not in names]
        for name, markers in gold.get("missing", {}).items():
            if name in names:
                column = [row[names.index(name)] for row in known[path]["rows"]]
                found += [f"{path}/{name}: marker {m} does not occur" for m in markers
                          if not any(v is not None and _is_marker(v, m) for v in column)]
        if gold["key"] and all(name in names for name in gold["key"]):
            rows = [tuple(row[names.index(k)] for k in gold["key"]) for row in known[path]["rows"]]
            if len(set(rows)) != len(rows):
                found.append(f"{path}: the expected key is not unique")
    return found


def run(snapshot, expected):
    passed, failed = defaultdict(int), defaultdict(list)
    for source, layers in snapshot:
        try:
            outcomes = list(examine(source, layers, expected["layers"], expected["relationships"]))
        except Exception as error:  # noqa: BLE001 - a crash is a benchmark result, not a reason to stop
            outcomes = [("runs", f"{source}/{layer['name']} ({type(error).__name__})", False) for layer in layers]
        for check, item, good in outcomes:
            if good:
                passed[check] += 1
            else:
                failed[check].append(item)
    scores = {}
    for check in CHECKS:
        total = passed[check] + len(failed[check])
        if total:
            scores[check] = {"passed": passed[check], "total": total,
                             "percent": round(100 * passed[check] / total, 1), "failed": sorted(failed[check])}
    overall = round(sum(s["percent"] for s in scores.values()) / len(scores), 1) if scores else 0.0
    return {"overall": overall, "checks": scores}


def compare(before, after):
    """Return newly failing and newly passing items. Totals can also change with expected.json."""
    worse, better = [], []
    for check in CHECKS:
        old = set(before["checks"].get(check, {}).get("failed", ()))
        new = set(after["checks"].get(check, {}).get("failed", ()))
        worse += [f"{check}: {item}" for item in sorted(new - old)]
        better += [f"{check}: {item}" for item in sorted(old - new)]
    return worse, better


def report(result, before=None):
    lines = ["| Check | Passed | Score | Change |", "|---|---|---|---|"]
    for check, score in result["checks"].items():
        old = (before or {}).get("checks", {}).get(check)
        change = f"{score['percent'] - old['percent']:+.1f}" if old else ""
        lines.append(f"| {CHECKS[check]} | {score['passed']} of {score['total']} | {score['percent']}% | {change} |")
    change = f"{result['overall'] - before['overall']:+.1f}" if before else ""
    lines.append(f"| **Average of the checks** | | **{result['overall']}%** | {change} |")
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path)
    parser.add_argument("--baseline", type=Path, default=HERE / "baseline.json")
    parser.add_argument("--save", action="store_true", help="Replace the baseline with this result")
    parser.add_argument("--failures", metavar="CHECK", help="List every failing item of one check")
    options = parser.parse_args()
    expected = json.loads((HERE / "expected.json").read_text(encoding="utf-8"))
    digest = hashlib.sha256(options.snapshot.read_bytes()).hexdigest()
    snapshot = list(load(options.snapshot))
    problems = mistakes(snapshot, expected)
    if problems:
        print("\n".join(["expected.json does not fit this snapshot:", *problems]))
        return 2
    result = run(snapshot, expected) | {"snapshot_sha256": digest}
    before = None
    if options.baseline.exists() and not options.save:
        before = json.loads(options.baseline.read_text(encoding="utf-8"))
        if before["snapshot_sha256"] != digest:
            print("The baseline was made from a different snapshot. Scores are not comparable.")
            return 2
    print(report(result, before))
    if options.failures:
        print("\n".join(["", *result["checks"].get(options.failures, {}).get("failed", ())]))
    if options.save:
        options.baseline.write_text(json.dumps(result, indent=1, ensure_ascii=False) + "\n", encoding="utf-8",
                                    newline="\n")
        return 0
    if before is None:
        return 0
    worse, better = compare(before, result)
    for title, items in (("Improved", better), ("Worse", worse)):
        if items:
            print("\n".join([f"\n{title} ({len(items)}):", *items]))
    return 1 if worse else 0


if __name__ == "__main__":
    raise SystemExit(main())
