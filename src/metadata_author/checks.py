# SPDX-License-Identifier: Apache-2.0
"""Find the records whose values break the rules that the data already holds, without ArcGIS and without their values."""
import csv
import hashlib
import io
import math
import re
import struct
from datetime import date, datetime, time, timedelta

from . import missing

# Listing more would only repeat a problem that the count already shows.
MAX_LISTED = 10_000
CODE, RANGE, SUBTYPE, LINK, REPEATED = "code", "range", "subtype", "link", "repeated key"
ORDER, SAME, ORIGIN = "date order", "same feature", "position 0, 0"
DOMAINS = frozenset({CODE, RANGE, SUBTYPE})
# A break of these can be right.
SUGGESTED = frozenset({LINK, REPEATED, SAME, ORIGIN})
# The field that the list names for a rule about the whole shape, and what the cursor reads for it.
SHAPE, BYTES, POINT = "Shape", "SHAPE@WKB", "SHAPE@XY"
# ArcGIS leaves Z and M out of the binary form, and only the slower text form keeps them.
TEXT = "SHAPE@WKT"
# More records than this would need too much memory to compare.
MAX_COMPARED = 2_000_000
PERSONAL = "personal field"
UNREAD = "definition not read"
JOINED = "a joined table can have subtypes"
HIDDEN = "the other table can hide records"
DIFFERENT = "values and rule are of different kinds"
FAILED = "records not read"
TOO_MANY = "too many records to compare"
HEADER = ("layer", "object_id", "field", "broken_rule")


def is_empty(value):
    """Treat blank text and numbers that are not finite as no value, as the profile does."""
    if value is None:
        return True
    if isinstance(value, str):
        return not value or value.isspace()
    return isinstance(value, float) and not math.isfinite(value)


def spellings(codes, kind):
    """Return the codes as a cursor gives them. A single-precision 0.1 is read as 0.10000000149."""
    found = set(codes)
    if kind == "Single":
        found.update(missing.single(code) for code in codes if isinstance(code, (int, float)))
    return found


def limits(domain_range, kind):
    low, high = domain_range
    if kind == "Single" and all(isinstance(end, (int, float)) for end in (low, high)):
        return min(low, missing.single(low)), max(high, missing.single(high))
    return low, high


def family(value):
    """Return the kind of a value. Values of two kinds cannot be compared."""
    if isinstance(value, str):
        return "text"
    if isinstance(value, datetime):
        return "moment", value.tzinfo is not None
    if isinstance(value, date):
        return "day"
    return "time" if isinstance(value, time) else "number"


class Different(Exception):
    """A value cannot be compared with its rule."""


def in_codes(codes, kind):
    known, families = spellings(codes, kind), set(map(family, codes))

    def fits(value):
        if value in known:
            return True
        if family(value) not in families:
            raise Different()
        return False
    return fits


def in_range(domain_range, kind):
    low, high = limits(domain_range, kind)
    kind_of_limits = family(low)

    def fits(value):
        if family(value) != kind_of_limits:
            raise Different()
        return low <= value <= high
    return fits


class Check:
    """One rule of one field, the number of records that break it and the object IDs of the first ones."""

    def __init__(self, field, rule, fits=None, reason="", to=""):
        self.field, self.rule, self.fits, self.reason, self.to = field, rule, fits, reason, to
        # Where each value was first seen, only for a key.
        self.first = {}
        self.records, self.ids = 0, []

    def stop(self, reason):
        self.reason, self.records, self.ids, self.first = reason, 0, [], {}

    def add(self, number):
        self.records += 1
        if number is not None and len(self.ids) < MAX_LISTED:
            self.ids.append(number)

    def see(self, value, subtype, number):
        if self.rule in (REPEATED, SAME):
            if value not in self.first:
                self.first[value] = (number,)
                return
            if self.first[value]:
                self.add(*self.first[value])
                self.first[value] = ()
            self.add(number)
        elif self.rule == SUBTYPE and isinstance(self.fits, dict):
            fits = self.fits.get(subtype)
            if fits and not fits(value):
                self.add(number)
        elif not self.fits(value):
            self.add(number)

    def record(self):
        if self.reason:
            return {"field": self.field, "rule": self.rule, "records": None, "reason": self.reason}
        return {"field": self.field, "rule": self.rule, "records": self.records, "listed": len(self.ids)}

    def sentence(self):
        if self.rule == LINK:
            return f"Value not found in {self.to}"
        return {CODE: "Code not in the domain", RANGE: "Value outside the allowed range",
                SUBTYPE: "Value does not fit the subtype", REPEATED: "Value of the key is repeated",
                ORDER: f"Date before {self.to}", SAME: "Same shape and values as another record, apart from its numbers",
                ORIGIN: "Position 0, 0 far from the others"}[self.rule]


def _drawn(shape):
    """Tell whether a shape in binary or text form holds a position. An empty one has no parts, or a point without numbers."""
    if isinstance(shape, str):
        return bool(re.search(r"\d", shape))
    return shape is not None and len(shape) > 12 and not (len(shape) < 40 and math.isnan(struct.unpack_from("<d" if shape[0] else ">d", shape, 5)[0]))


# Files and other tools bring their own row numbers along.
_ROW_NUMBER = re.compile(r"(?:objectid|fid|oid|gid|gml_id|ogc_fid)(?:_?\d+)?|globalid", re.IGNORECASE)
# ArcGIS overlays name the row number of each layer they join.
_JOINED_NUMBER = re.compile(r"fid_.+", re.IGNORECASE)


# Letters and digits without a space, and no moment such as 2024-05-01T10:00.
_CODE = re.compile(r"(?!.*\d{4}-\d\d-\d\d)(?=.*\d)(?=.*[^\W\d_])\S{1,60}")
# In a table of this size, flat names and readings repeat, but a code of the record does not.
_ENOUGH = 100


def codes(rows, count):
    """Return the places of the columns that hold another code in every row, or None when there are too many. The values are kept as hashes."""
    seen = {place: set() for place in range(count)}
    total = 0
    for row in rows:
        for place, known in list(seen.items()):
            value = row[place]
            mark = hash(value)
            if mark in known or not isinstance(value, str) or not _CODE.fullmatch(value):
                total -= len(seen.pop(place))
            else:
                known.add(mark)
                total += 1
        if not seen:
            break
        if total > 2 * MAX_COMPARED:
            return None
    return set(seen)


class Same(Check):
    """Records with the same shape and the same values. Only a hash is kept, and only until the check ends."""

    def __init__(self, columns, possible=(), reason="", shape=BYTES):
        super().__init__(SHAPE, SAME, reason=reason)
        self.columns = [*columns, shape]
        # Fields that may hold a code of the record. They are looked at first.
        self.possible = list(possible)

    def leave_out(self, places):
        if places is None:
            self.stop(TOO_MANY)
            return
        found = {self.possible[place] for place in places}
        self.columns = [name for name in self.columns if name not in found]

    def see_row(self, values, number):
        *values, shape = values
        if _drawn(shape):
            self.see(hashlib.blake2b(repr(values).encode("utf-8", "surrogatepass") + (shape.encode() if isinstance(shape, str) else bytes(shape)), digest_size=16).digest(), None, number)
            if len(self.first) > MAX_COMPARED:
                self.stop(TOO_MANY)

    def finish(self):
        self.first = {}


# What stands for an end date that nobody filled in, or for a time without a date.
_NO_END = frozenset((*missing.FIRST_DAYS, date.min, date(1753, 1, 1), date(1899, 12, 31), date(1969, 12, 31)))


class Order(Check):
    """An end date before its start date."""

    def __init__(self, start, end, reason=""):
        super().__init__(end, ORDER, reason=reason, to=start)
        self.columns = [start, end]

    def see_row(self, values, number):
        start, end = values
        if start is None or end is None:
            return
        if family(start) != family(end):
            self.stop(DIFFERENT)
            return
        if not end < start or (end.date() if isinstance(end, datetime) else end) in _NO_END:
            return
        if isinstance(end, datetime) and end.time() == time.min and start - end < timedelta(days=1):
            # A day without a time lasts until midnight.
            return
        self.add(number)

    def finish(self):
        pass


# Fewer points than this leave wide gaps, also around a real point at 0, 0.
_MANY = 100
# A geodatabase in degrees gives 0 back as 0.00000000000006.
_ZERO = 1e-8
# In degrees. Coordinates in metres do not stay within 180 over such a distance.
_WORLD = 90


class Origin(Check):
    """A point at 0, 0 while all other points stay far away from there."""

    def __init__(self):
        super().__init__(SHAPE, ORIGIN)
        self.columns = [POINT]
        self.box = None
        self.others, self.nearest = 0, math.inf
        self.axis = False

    def see_row(self, values, number):
        x, y = values[0] or (None, None)
        if is_empty(x) or is_empty(y):
            return
        x, y = (0 if abs(place) < _ZERO else place for place in (x, y))
        if x == y == 0:
            self.add(number)
            return
        self.others += 1
        self.axis = self.axis or x == 0 or y == 0
        self.nearest = min(self.nearest, max(abs(x), abs(y)))
        if self.box is None:
            self.box = [x, y, x, y]
        else:
            left, bottom, right, top = self.box
            if x < left or x > right or y < bottom or y > top:
                self.box = [min(x, left), min(y, bottom), max(x, right), max(y, top)]

    def finish(self):
        if self.box:
            left, bottom, right, top = self.box
            size = max(right - left, top - bottom)
            # Overseas places can put 0, 0 inside the box although nothing is near it.
            if max(left, -right, bottom, -top) > size > 0 or self.others >= _MANY and self.nearest > size / 10:
                return
            # A layer of the world surrounds 0, 0, where there is only sea. In a regular grid other points share its lines.
            if (size > _WORLD and left >= -180 and right <= 180 and bottom >= -90 and top <= 90
                    and self.others >= _MANY and self.nearest > 1 and not self.axis):
                return
        self.records, self.ids = 0, []


_ENDS = (("start", "end"), ("start", "finish"), ("start", "stop"), ("begin", "end"), ("from", "to"), ("from", "until"))


_TURN = re.compile(r"(?:^|[\W_]|(?<=[a-z])(?=[A-Z]))(?i:last|latest|recent|next|prev(?!ent))")


def date_pairs(kinds):
    """Return the start and end dates that the names of the fields pair, such as valid_from and valid_to."""
    # The last start of a pump can come after its last end. Opened and closed are no pair, because a closed road opens again.
    names = {name.casefold(): name for name, kind in kinds.items()
             if kind in ("Date", "DateOnly", "TimestampOffset") and not _TURN.search(name.rpartition(".")[2])}
    pairs = {(name, names[other]): None for low, name in names.items() for start, end in _ENDS
             for table, dot, bare in [low.rpartition(".")] for other in [table + dot + bare.replace(start, end)] if other != low and other in names and kinds[names[other]] == kinds[name]}
    return list(pairs)


def domain_test(domain, codes, kind):
    if domain.get("kind") == "range":
        ends = domain.get("range") or [None]
        if None in ends or family(ends[0]) != family(ends[-1]) or not ends[0] <= ends[-1]:
            # No value fits a range that ends before it starts, or one with NaN.
            return None
        return in_range(ends, kind)
    return in_codes(codes, kind) if codes else None


def plan(structure, layer, hidden=frozenset()):
    """List the rules of a layer. hidden names the tables that may not show all of their records."""
    kinds = {name: kind for name, _, kind, _ in structure.columns}
    public = {field["name"] for field in layer["fields"] if field.get("personal") is False}
    subtypes, found = structure.subtypes, []

    def add(field, rule, fits=None, reason="", to=""):
        reason = PERSONAL if field not in public else reason
        found.append(Check(field, rule, None if reason else fits, reason or ("" if fits or rule == REPEATED else UNREAD), to))

    varying = {entry["field"] for item in subtypes["items"] for entry in item["fields"]} if subtypes else set()
    own = subtypes["field"] if subtypes else ""
    for name, codes in structure.certain.items():
        if name in kinds and name != own:
            domain = structure.domains[name]
            add(name, RANGE if domain["kind"] == "range" else CODE, domain_test(domain, codes, kinds[name]))
    bare = varying | {own} - {""}
    if structure.unread or subtypes and own not in kinds:
        for name in kinds:
            if name in structure.assigned or name.rpartition(".")[2] in bare:
                add(name, CODE, reason=UNREAD if structure.unread else JOINED)
    else:
        for name in structure.uncertain:
            add(name, CODE, reason=JOINED)
        if own:
            add(own, SUBTYPE, in_codes([item["code"] for item in subtypes["items"]], kinds[own]))
        for name in (name for name in kinds if name in varying and name != own):
            tests = {item["code"]: domain_test(entry["domain"], entry["codes"], kinds[name])
                     for item in subtypes["items"] for entry in item["fields"] if entry["field"] == name}
            reason = PERSONAL if own not in public else UNREAD if None in tests.values() else ""
            add(name, SUBTYPE, tests, reason)
    for link in layer.get("links") or ():
        target = layer["_targets"][link["from_field"]]
        add(link["from_field"], LINK, target.holds, HIDDEN if link["to"] in hidden else "", link["to"])
    for name in layer.get("_repeated") or ():
        add(name, REPEATED)
    found += [Order(start, end, "" if {start, end} <= public else PERSONAL) for start, end in date_pairs(kinds)]
    shape = layer.get("geometry", "table").partition(" ")[0]
    if shape in ("points", "lines", "polygons"):
        keys = {field["name"] for field in layer["fields"] if field.get("key")}
        # A second number of the record would hide that it is stored twice.
        ignored = keys | set(layer.get("_numbers") or ()) | structure.tracking

        def counts(name):
            bare = name.rpartition(".")[2]
            return (name not in ignored and bare not in structure.tracking and not _ROW_NUMBER.fullmatch(bare)
                    and not (kinds[name] != "String" and _JOINED_NUMBER.fullmatch(bare)))
        names = [name for name in kinds if counts(name)]
        possible = [field["name"] for field in layer["fields"] if field["name"] in names and field["type"] == "String"
                    and field.get("personal") is False and field["filled"] == field["rows"] >= _ENOUGH and field.get("distinct") is None]
        found.append(Same(names, possible, TOO_MANY if layer["count"] > MAX_COMPARED else "",
                          TEXT if layer.get("_heights") else BYTES))
    if layer.get("_single_points"):
        found.append(Origin())
    return found


def reads(check):
    """Return the columns that a rule needs."""
    return getattr(check, "columns", None) or [check.field]


def run(checks, columns, rows, own="", markers=None):
    """Give every value to its rules. Each row starts with its object ID, or None, and then holds the columns."""
    places = {name: place for place, name in enumerate(columns, 1)}
    active = [(check, places[check.field], (markers or {}).get(check.field)) for check in checks if not hasattr(check, "columns")]
    whole = [(check, [(places[name], (markers or {}).get(name) or () if check.rule == ORDER else ()) for name in check.columns])
             for check in checks if hasattr(check, "columns")]
    subtype = places.get(own)
    for row in rows:
        broken = False
        for check, place, skipped in active:
            value = row[place]
            if is_empty(value) or skipped and missing.canonical(value) in skipped:
                continue
            try:
                check.see(value, row[subtype] if subtype else None, row[0])
            except Different:
                check.stop(DIFFERENT)
                broken = True
        if broken:
            active = [entry for entry in active if not entry[0].reason]
        for check, parts in whole:
            if not check.reason:
                check.see_row([None if skipped and missing.canonical(row[place]) in skipped else row[place]
                               for place, skipped in parts], row[0])
    for check, _ in whole:
        check.finish()


# A spreadsheet runs a cell that starts with one of these. Some regions split the line at semicolons or tabs.
_FORMULA = re.compile(r'(^|[;\t\r\n])([\s"]*)(?=[=+\-@\uff1d\uff0b\uff0d\uff20])')


def _cell(text):
    return _FORMULA.sub(r"\1\2'", text)


def listing(layers):
    """Write one line for each listed record, without any value."""
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(HEADER)
    for layer in layers:
        for check in layer["rule_checks"]:
            writer.writerows((_cell(layer["name"]), number, _cell(check.field), _cell(check.sentence())) for number in check.ids)
    return output.getvalue()


def is_own(text):
    """Tell whether a list was written here, by its first line."""
    return text.partition("\n")[0].rstrip("\r") == ",".join(HEADER)
