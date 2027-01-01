# SPDX-License-Identifier: Apache-2.0
"""Format 1 wire representation for an authoring session."""
import hashlib
import json
import math
from datetime import date, datetime, time
from decimal import Decimal

from . import mdgen

FORMAT = 1
_LAYER = ["name", "count", "geometry", "crs", "extent_wgs84", "multipart", "empty_shapes", "filtered", "geometry_check", "geometry_problems", "joined"]
_FIELD = frozenset(["alias", "name", "type", "rows", "filled", "personal", "suggested"])
_MEASURED = _FIELD.union(("range", "values", "longest", "distinct", "stats", "codes", "codes_omitted", "domain", "missing", "key", "values_withheld"))


def dumps(doc):
    """Make the UTF-8 representation independent of Windows newline settings."""
    return json.dumps(doc, sort_keys=True, indent=1, allow_nan=False, ensure_ascii=False) + "\n"


def answers_digest(a):
    return hashlib.sha256(dumps(a).encode()).hexdigest()


def _plain(value):
    """Project ArcPy scalar and collection values onto JSON types."""
    match value:
        case dict():
            return {str(key): _plain(value[key]) for key in value}
        case tuple() | list():
            return list(map(_plain, value))
        case date() | time():
            return value.isoformat()
        case bytes() | bytearray() | memoryview():
            return None
        case Decimal() if not value.is_finite():
            return None
        case Decimal():
            if value == value.to_integral_value():
                return int(value)
            return _plain(float(value))
        case float() if not math.isfinite(value):
            return None
        case _:
            return value


def wkid(lyr):
    code = lyr.get("wkid")
    if code:
        return int(code)
    parts = str(lyr.get("crs", "")).replace(")", " ").split("WKID ")
    if len(parts) > 1:
        token = parts[-1].partition(" ")[0]
        if token.isdecimal():
            return int(token)
    return None


def _layer_record(item, service_ids, answers):
    exported = {key: item.get(key) for key in _LAYER}
    exported["id"] = service_ids.get(item["name"])
    exported["wkid"] = wkid(item)
    columns = []
    for source in item["fields"]:
        allowed = _FIELD if source.get("personal", True) else _MEASURED
        column = {name: source[name] for name in source.keys() & allowed}
        if "suggested" in column and isinstance(column["suggested"], dict):
            info = column["suggested"]
            column["suggested"] = {k: info[k] for k in ("basis", "meaning", "unit", "role") if k in info}
        text, basis = mdgen.meaning_basis(answers, item["name"], source)
        column["meaning"] = {"text": text, "unit": mdgen.field_unit(answers, item["name"], source), "basis": basis}
        columns.append(column)
    exported["fields"] = columns
    exported["notes"] = [note for note in item.get("notes") or [] if note in mdgen.NOTES]
    if "rule_checks" in item:
        exported["rule_checks"] = [check.record() for check in item["rule_checks"]]
    subtypes = mdgen.visible_subtypes(item)
    if subtypes:
        exported["subtypes"] = subtypes
    return _plain(exported)


def _stamp(instant):
    if isinstance(instant, datetime):
        if any((instant.hour, instant.minute, instant.second)):
            return instant.replace(tzinfo=None).isoformat(timespec="seconds")
        return instant.date().isoformat()
    return instant.isoformat()


def profile_doc(map_name, layers, ids, tool_version, day, answers=None):
    records = [_layer_record(item, ids, answers or {}) for item in layers]
    visible = [dict(item, fields=[field for field in item["fields"] if field.get("personal") is False])
               for item in layers]
    coverage = mdgen.time_span(visible)
    links = [link for item in layers for link in item.get("links") or []]
    return {
        "format": FORMAT,
        "map": map_name,
        "tool": str(tool_version),
        "profiled": day.isoformat(),
        "answers": None if answers is None else answers_digest(answers),
        "layers": records,
        **({"relationships": links} if links else {}),
        "time_span": list(map(_stamp, coverage)) if coverage else None,
    }


def _known(value):
    """Accept a name from an older file only when it can be shown."""
    return (isinstance(value, str) and 0 < len(value) <= 128 and value.isprintable() and not mdgen.looks_personal(value)
            and not mdgen.CREDENTIAL.search(value))


def add_changes(layers, map_name, text):
    """Tell each layer what differs from the profile of the last run. A file that cannot be read says nothing."""
    for layer in layers:
        layer.pop("changes", None)
    try:
        old = json.loads(text)
        if old["format"] != FORMAT or old["map"] != map_name:
            return
        day = date.fromisoformat(old["profiled"]).isoformat()
        before = {item["name"]: ({field["name"]: field["type"] for field in item["fields"]}, item["count"], item["filtered"])
                  for item in old["layers"]}
    except (ValueError, KeyError, TypeError, RecursionError):
        return
    for layer in layers:
        if layer["name"] not in before:
            continue
        fields, count, filtered = before[layer["name"]]
        now = {field["name"]: field["type"] for field in layer["fields"]}
        lines = []
        # Another filter changes the number of rows without any change in the data, and the filter itself is not stored.
        if type(count) is int and count >= 0 and count != layer["count"] and filtered is False and not layer.get("filtered"):
            lines.append(mdgen.count_change(layer, count))
        for title, names in (("New", [name for name in now if name not in fields]),
                             ("Removed", [name for name in fields if name not in now and _known(name)]),
                             ("Changed type of", [name for name in now if name in fields and fields[name] != now[name]])):
            if names:
                lines.append(f"{title} {'field' if len(names) == 1 else 'fields'}: {mdgen.some(names)}")
        if lines:
            layer["changes"] = {"since": day, "lines": lines}
