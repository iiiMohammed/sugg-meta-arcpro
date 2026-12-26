# SPDX-License-Identifier: Apache-2.0
"""Derive a field annotation from the spelling of a column and its context."""
import re
from typing import NamedTuple

from . import meanings

# Keys are interoperability values written to the answers file. These links
# describe data usage. They are unrelated to the licence of this application.
_CC = "https://creativecommons.org/"
_ODC = "https://opendatacommons.org/licenses/"
LICENCES = {
    "CC-BY-4.0": ("Creative Commons Attribution 4.0 International", _CC + "licenses/by/4.0/"),
    "CC-BY-SA-4.0": ("Creative Commons Attribution Share Alike 4.0 International", _CC + "licenses/by-sa/4.0/"),
    "CC-BY-3.0-IGO": ("Creative Commons Attribution 3.0 IGO", _CC + "licenses/by/3.0/igo/legalcode"),
    "CC0-1.0": ("Creative Commons Zero v1.0 Universal", _CC + "publicdomain/zero/1.0/"),
    "ODbL-1.0": ("Open Data Commons Open Database License v1.0", _ODC + "odbl/1-0/"),
    "PDDL-1.0": ("Open Data Commons Public Domain Dedication and License v1.0", _ODC + "pddl/1-0/"),
}

_LANGUAGE = {
    "ar": "Arabic", "en": "English", "es": "Spanish", "fa": "Persian", "fr": "French",
    "pt": "Portuguese", "ru": "Russian", "tr": "Turkish", "ur": "Urdu", "zh": "Chinese",
}
# A unit that no ordinary word or abbreviation is likely to spell. It may be joined to the word before it.
_CLEAR = {
    "sqkm": "km²", "sqmi": "mi²", "sqft": "ft²", "acres": "acres", "acre": "acres", "hectares": "ha",
    "kilometers": "km", "kilometres": "km", "miles": "mi", "feet": "ft",
    "inches": "in", "kbps": "kbps", "mbps": "Mbps", "gpm": "gpm", "kmh": "km/h", "kph": "km/h", "mph": "mph",
    "knots": "kn", "percent": "%", "celsius": "°C", "fahrenheit": "°F", "hpa": "hPa",
}
# Short units are read only as a separate last word.
_WORD = {
    "km2": "km²", "m2": "m²", "km²": "km²", "m²": "m²", "sqm": "m²", "m3": "m³", "ft2": "ft²",
    "mi2": "mi²", "km": "km", "ha": "ha", "kg": "kg", "pct": "%", "ft": "ft", "cm": "cm", "mm": "mm", "kts": "kn", "psi": "psi", "kwh": "kWh",
    "sqmi": "mi²", "usd": "US dollars", "acr": "acres",
}
_LENGTHS = frozenset("""alt altitude breadth circumference depth diam diameter dist distance elev elevation head height length
    level perimeter radius rise size thickness width""".split())
_TIMES = frozenset("delay duration elapsed lat latency ping time".split())
_TEMPERATURES = frozenset("temp temperature".split())
# These letters are units only beside a quantity that they measure. MED_AGE_M is the median age of males.
_SIZES = _LENGTHS | {"area", "uncertainty", "accuracy", "in"}
_BESIDE = {"m": (_LENGTHS, "m"), "meters": (_SIZES, "m"), "metres": (_SIZES, "m"),
           "mi": (_LENGTHS, "mi"), "in": (_LENGTHS, "in"), "ms": (_TIMES, "ms"), "c": (_TEMPERATURES, "°C"), "f": (_TEMPERATURES, "°F"), "mb": (frozenset({"pressure"}), "hPa")}
_AREA_OF = {"m": "m²", "km": "km²", "ft": "ft²", "mi": "mi²"}
# Beside these words a length or area is only half of the unit, such as a price per m².
_RATIOS = frozenset("cost density fare flow par per por price rate speed velocity".split())
_COMPOUND = frozenset({"m", "km", "ft", "mi", "m²", "km²", "ft²", "mi²", "ha", "acres", "m³", "kg", "kWh"})
_PEOPLE = frozenset("people persons pop population".split())
_NUMERIC = frozenset(("SmallInteger", "Integer", "BigInteger", "Single", "Double"))
_WRITTEN = re.compile(r"[(\[]\s*([^()\[\]]{1,40}?)\s*[)\]]\s*$")
_SYMBOLS = {"%": "%", "m": "m", "°": "degrees", "deg": "degrees", "degrees": "degrees", "km²": "km²", "m²": "m²",
            "°c": "°C", "°f": "°F", "$": "$", "m³": "m³", "m/s": "m/s", "km/h": "km/h", "in": "in", "mi": "mi"}
_LATITUDE, _LONGITUDE = frozenset({"lat", "latitude"}), frozenset({"lon", "long", "lng", "longitude"})
_COORDINATE_ENDS = frozenset({"dd", "dec", "deg", "wgs84"})
_JOINED = {**_CLEAR, "meters": "m", "metres": "m", "km": "km"}
_STEMS = tuple(sorted(_SIZES, key=len, reverse=True))


def _words(label):
    label = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", label or "")
    return re.findall(r"[^\W_]+", label.casefold())


def _halves(name):
    """Split a coordinate column into the text before the axis, the axis and the text after it."""
    parts = re.split(r"([\W_]+)", name.casefold())
    last = len(parts) - 1
    while last > 0 and parts[last] in _COORDINATE_ENDS:
        last -= 2
    word = parts[last] if last >= 0 else ""
    for axis, spellings in (("latitude", _LATITUDE), ("longitude", _LONGITUDE)):
        if word in spellings or word.endswith(axis):
            stem = word.removesuffix(axis) if word.endswith(axis) else ""
            return "".join(parts[:last]) + stem, axis, "".join(parts[last + 1:])
    return None


# The size of one unit in metres or square metres.
AREAS = {"m²": 1, "km²": 1_000_000, "ha": 10_000, "ft²": 0.09290304, "mi²": 2_589_988.110336, "acres": 4046.8564224}
LENGTHS = {"m": 1, "km": 1000, "ft": 0.3048, "mi": 1609.344}
_WHOLE_SHAPE = frozenset("a boundary calc calculated drawn feature gis in inside line measured of polygon shape the this total".split())


_SPELLED = frozenset("foot hectare kilometer kilometre meter metre mile sq square".split())


def _beside_unit(label):
    """Return the words of a label that name no unit."""
    words = _words(label)
    # Areasqkm joins the unit to the quantity.
    for stem in ("area", "length"):
        if words and words[-1].startswith(stem) and words[-1][len(stem):] in _JOINED:
            words[-1] = stem
    # The f of f_area_m2 stands for floor and not for a unit.
    return {word for place, word in enumerate(words, 1) if word not in _CLEAR and word not in _WORD and word not in _SPELLED
            and (word not in _BESIDE or len(word) == 1 and place < len(words))}


def size_of_shape(labels, unit, geometry, layer=""):
    """Return the size of the unit when a field states the area or length of the whole shape, or 0.

    Every label must agree: the name, the alias and the meaning. Floor_area_m2, or AREA with the alias Floor area,
    measures only a part. A bare ACRES measures all of it, and so does District area in a layer named Districts.
    A line needs the word length, because road_km can be a kilometre post. River_length_km often describes the river
    and not one of its segments.
    """
    # Only the last word names one record: a building area in Building parcels is a part of the parcel.
    record = re.split(r"\b(?:by|for|from|in|of|per|with|within)\b", " ".join(_words(layer)))[0].split()
    own = {form for word in [word for word in record if not word.isdigit()][-1:]
           for form in (word, word.removesuffix("s"), re.sub("ies$", "y", word))}
    # Depth_m in Depth contours is still a depth, and the area of a building often adds up its floors.
    own -= _SIZES | {"bldg", "building", "floor", "house", "structure"}
    said = {word for label in labels if label for word in _beside_unit(label)}
    if geometry.startswith("lines"):
        own = set()
        if said.isdisjoint({"length", "len"}) or "total" in said:
            return 0
    for shape, units, measures in (("polygons", AREAS, {"area"}), ("lines", LENGTHS, {"length", "len"})):
        if geometry.startswith(shape) and unit in units and all(
                _beside_unit(label) <= measures | _WHOLE_SHAPE | own for label in labels if label):
            return units[unit]
    return 0


def coordinate(name):
    found = _halves(name)
    return found[1] if found else ""


def partner(name, names=None):
    """Return the other half of a coordinate pair, or an empty string."""
    found = _halves(name)
    if not found:
        return ""
    before, axis, after = found
    return next((other for spelling in sorted(_LONGITUDE if axis == "latitude" else _LATITUDE)
                 if (other := before + spelling + after) in (names or ())), "")


# The spellings that name a unit wherever they stand.
UNIT_WORDS = frozenset((*_WORD, *_CLEAR))


def _measured(words):
    """Read a unit from the last words of a label."""
    while words and re.fullmatch(r"\d{2,4}", words[-1]):
        words = words[:-1]
    if not words:
        return ""
    last = words[-1]
    unit = _WORD.get(last) if len(words) > 1 else None
    if unit is None and re.fullmatch(r"[a-z]{3,}\d\d(?:\d\d)?", last):
        last = last.rstrip("0123456789")
        unit = _WORD.get(last) if len(words) > 1 else None
    before = words[:-1]
    if unit is None and last in _CLEAR:
        unit = _CLEAR[last]
    if unit is None and last in _BESIDE and _BESIDE[last][0].intersection(before):
        unit = _BESIDE[last][1]
    if unit is None:
        # A joined unit must follow a quantity: lengthkm and areainmeters, but not smiles or gasmeters.
        for spelling, clear in _JOINED.items():
            stem = last.removesuffix(spelling)
            if stem != last and (spelling.startswith("sq") or stem.endswith(_STEMS)):
                unit, before = clear, [*before, next((w for w in _STEMS if stem.endswith(w)), "")]
                if "area" in stem:
                    before.append("area")
                break
    if unit is None:
        return ""
    joined = {word.rstrip("0123456789") for word in before}
    if unit in ("km²", "mi²", "ha") and _PEOPLE & joined:
        return "people/" + unit
    if unit in _COMPOUND and (_RATIOS & joined or any(w in _WORD or w in _CLEAR for w in before)):
        return ""
    if "area" in joined:
        return _AREA_OF.get(unit, unit)
    return unit


# Nothing is counted per knot or per degree Celsius, so the name before such a unit is the quantity itself.
_OWN_QUANTITY = frozenset({"kn", "kWh", "°C", "°F", "hPa", "psi", "kbps", "Mbps", "km/h", "mph", "gpm", "US dollars", "ms"})
_MEASURED_ENDS = ("length", "width", "height", "depth", "diam", "diameter", "area", "elev")


AMOUNTS = frozenset("""bandwidth budget consumption demand download fee gdp gust income production revenue salary tax
    throughput upload usage value wind""".split())
# The quantities that each unit can measure, as whole words and as the ends of joined words. Lengths are the rest.
_FITTING = {
    "m": (_LENGTHS - {"level"}, tuple(end for end in _MEASURED_ENDS if end != "area")),
    **{unit: ({"area"}, ("area",)) for unit in AREAS},
    "m³": ({"volume", "capacity"}, ("volume",)),
    "kg": ({"weight", "mass", "capacity"}, ("weight",)),
    "%": ({"rate"}, ("rate",)),
}


def _without_unit(name, spelled_out=str):
    """Return bldg_height for bldg_height_m, or nothing when the last word is not a unit on its own.

    Spelled_out puts a name into English words, because hauteur_cm is a height too.
    """
    words = _words(name)
    unit = _measured(words)
    # pop_km2 holds people for each km², which is not the population.
    if len(words) < 2 or not unit or "/" in unit or words[-1] not in {*_WORD, *_CLEAR, *_BESIDE}:
        return ""
    # Without its unit, cost_per_usd would end in the middle of a phrase.
    if words[-2] in {"per", "por", "par"}:
        return ""
    # In a network test lat_ms is a latency and no latitude.
    if unit == "ms" and "lat" in words:
        return ""
    # Likewise hh_km2 is no household and volume_ha is no volume.
    fitting, endings = _FITTING.get(unit, _FITTING["m"])
    if unit in _OWN_QUANTITY:
        # Bldg_usd is no building and max_psi no maximum.
        fitting = MEASURED | AMOUNTS
    if not any(word in fitting or word.endswith(endings) for word in words[:-1] + _words(spelled_out("_".join(words[:-1])))):
        return ""
    # length_in_m
    return "_".join(words[:-2] if words[-2] == "in" and len(words) > 2 else words[:-1])


def unit_of(name, alias, data_type, names=()):
    """Return a unit only where the alias or name states it, or for a coordinate in degrees."""
    if data_type not in _NUMERIC:
        return ""
    written = _WRITTEN.search(alias or "")
    if written:
        symbol = written[1].casefold()
        if written[1] in {"M", "F", "C"}:
            # A capital letter in brackets can mean male, female or a class.
            return ""
        unit = _SYMBOLS.get(symbol) or _WORD.get(symbol) or _CLEAR.get(symbol)
        if unit:
            return unit
        if "/" in symbol:
            return ""
    for label in (name, alias):
        unit = _measured(_words(label))
        if unit:
            return unit
    if "$" in (alias or ""):
        return "$"
    if data_type in ("Single", "Double") and coordinate(name) and (
            partner(name, names) or "itude" in name.casefold()):
        return "degrees"
    return ""


# Beside one of these words a number is a measurement, even in a coded domain of pipe sizes.
MEASURED = (_LENGTHS - {"level"}) | _TIMES | _TEMPERATURES | frozenset("""age amount area capacity cost current density energy
    flow force mass power price pressure rate speed velocity voltage volume weight""".split())
# Without a measurement word, these name a number that identifies, counts, ranks or switches something.
_UNMEASURED = frozenset("""bool category class code codes count day dow enabled fid flag globalid hour id ids index
    indicator key minute month no num number numeric objectid oid order pop population postal postcode priority rank
    ref scalerank second seq sequence sort status type version week weekday year yr zip zipcode zoom
    monday tuesday wednesday thursday friday saturday sunday""".split())
_ID_ENDING = re.compile(r"(?!.*(?:humid|fluid|solid|liquid|grid|paid|acid)$)(?:.{2,}id|.+code)")


def takes_unit(name, alias, data_type, coded=False, names=()):
    """Say whether to ask for a unit. List a numeric field when the labels leave doubt."""
    if data_type not in _NUMERIC:
        return False
    if unit_of(name, alias, data_type, names):
        return True
    words = [word.rstrip("0123456789") or word for label in (name, alias) for word in _words(label)]
    if MEASURED.intersection(words) or any(word.endswith(_MEASURED_ENDS) for word in words):
        return True
    return not (coded or words[0] in {"is", "has"} or _UNMEASURED.intersection(words)
                or any(map(_ID_ENDING.fullmatch, words)))


_EVENT = {
    "publication": ("Public release date", "published publication_date date_published"),
    "creation": ("Initial entry date", "create_date created creation_date date_created created_date createddate created_at"),
    "revision": ("Date of the latest edit", """modified date_modified update_date updated edited_date last_updated last_edited_date
                 lastupdate last_update last_updated_date date_updated updated_date updated_at date_modified date_edited last_modified
                 lastmodified modification_date"""),
    "validityBegins": ("Start of the effective period", "effective_date effective_from validon valid_on validfrom valid_from"),
    "validityExpires": ("End of the effective period", "expires_on valid_until expiry_date validto valid_to"),
}
DATE_ROLES = tuple(_EVENT)
_DATE_INDEX = {column: event for event, (_, group) in _EVENT.items() for column in group.split()}
_TEMPORAL = frozenset(("TimestampOffset", "DateOnly", "Date"))


class _Hint(NamedTuple):
    text: str = ""
    role: str = ""
    unit: str = ""


def _level_prefix(token):
    return len(token) == 4 and token.startswith("adm") and token[3] in "0123456789"


def is_cod_ab(field_names):
    """Require a complete administrative code column before interpreting related names."""
    for column in field_names:
        prefix, _, attr = str(column).casefold().partition("_")
        if attr == "pcode" and _level_prefix(prefix):
            return True
    return False


_CONTEXT = {
    "area_sqkm": _Hint("Area inside the boundary", unit="km²"),
    "level": _Hint("Administrative tier, with the country at tier zero"),
    "lang": _Hint("Language used by the primary labels"),
    "version": _Hint("Boundary release number", "edition"),
    "date": _Hint("Boundary source date", "creation"),
    "updated": _Hint("Boundary revision date", "revision"),
    "center_lat": _Hint("Latitude of the centre", unit="degrees"),
    "center_lon": _Hint("Longitude of the centre", unit="degrees"),
}


def _boundary(column):
    """Parse current and legacy administrative column identifiers."""
    if column in _CONTEXT:
        return _CONTEXT[column]
    if column in {"valid_from", "validfrom", "valid_on", "validon"}:
        return _Hint("Date this area takes effect", "validityBegins")
    if column in {"valid_to", "validto"}:
        return _Hint("Date this area ceases to apply", "validityExpires")
    if column in ("lang1", "lang2", "lang3"):
        return _Hint(f"Language of labels with suffix _name{column[-1]}")
    if not _level_prefix(column[:4]):
        return None
    n, suffix = column[3], column[4:]
    if suffix.startswith("alt") and len(suffix) in (6, 7) and suffix[3].isdigit():
        language = _LANGUAGE.get(suffix[4:].removeprefix("_"))
        if language:
            return _Hint(f"{language} name variant {suffix[3]} for a level {n} area")
    if not suffix.startswith("_"):
        return None
    key = suffix[1:]
    if key in _LANGUAGE:
        return _Hint(f"{_LANGUAGE[key]} name for a level {n} area", "place")
    if key in {"name1", "name2", "name3"}:
        return _Hint(f"Level {n} area name in the language marked by lang{key[-1]}")
    return {
        "pcode": _Hint(f"Place code at administrative level {n}", "identifier"),
        "name": _Hint(f"Primary name at administrative level {n}", "place"),
        "type": _Hint(f"Kind of level {n} division"),
        "ref": _Hint(f"Reference name for the level {n} division"),
        "srcid": _Hint(f"Original identifier at level {n}", "identifier"),
    }.get(key)


def _general(column, data_type):
    event = _DATE_INDEX.get(column)
    if event and data_type in _TEMPORAL:
        return _Hint(_EVENT[event][0], event)
    start, _, ending = column.rpartition("_")
    subject = " ".join(start.replace("_", " ").split())
    if subject:
        if ending == "id":
            return _Hint(f"Key for {subject}", "identifier")
        if ending in _LANGUAGE and subject != "adm":
            return _Hint(f"{subject.capitalize()} in {_LANGUAGE[ending]}")
    return _Hint()


def suggest(name, alias, ftype, cod_ab=False, inherited=None, alias_meaning=None, names=(), table=None):
    """Prefer explicit shared meanings. Accept only an alias vetted by the caller.

    table is a meanings.Table of the whole layer. Without it, only the rules of this module apply.
    """
    column = name.casefold()
    contextual = _boundary(column) if cod_ab else None
    hint = contextual or _general(column, ftype)
    shared = inherited or {}
    written, basis = table.meaning(name, ftype) if table else ("", "")
    unit, date_role = table.detail(name) if table else ("", "")
    # Beside name_fr and name_ja, name_id holds the Indonesian name.
    role = "" if written.endswith(" in Indonesian") else hint.role or date_role
    repeats = meanings.same_text(alias_meaning, name)
    measure = shared.get("unit") or hint.unit or unit_of(name, alias, ftype, names) or (
        unit if ftype in _NUMERIC else "")
    choices = (
        (shared.get("meaning"), shared.get("basis") or "other map"),
        ("" if repeats else alias_meaning, "data source"),
        (contextual and contextual.text, "COD-AB glossary"),
        (written if basis not in ("name rule", meanings.READABLE) else "", basis),
        (written if basis == "name rule" else "", basis),
        (hint.text if table is None or role in _EVENT else "", "name rule"),
        (alias_meaning, "data source"),
        (written, basis),
    )
    if measure and not any(entry[0] for entry in choices) and table:
        choices = (table.meaning(_without_unit(name, table.spelled_out), ftype),)
    text, origin = next((entry for entry in choices if entry[0]), ("", ""))
    if ftype not in _TEMPORAL and role in _EVENT:
        role = ""
    if text or role or measure:
        return {"basis": origin, "role": role, "unit": measure, "meaning": text}
    return None


def contradicted(unit, axis, limits):
    """Reject a unit that the stored values rule out: a latitude of 2,700,000 or a percentage kept as 0.4."""
    if not limits:
        return False
    low, high = limits
    if unit == "degrees" and axis:
        return max(abs(low), abs(high)) > (90 if axis == "latitude" else 360)
    return unit == "%" and 0 <= low and 0 < high <= 1
