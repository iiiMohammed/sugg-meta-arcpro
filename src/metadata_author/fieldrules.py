# SPDX-License-Identifier: Apache-2.0
"""Derive a field annotation from the spelling of a column and its context."""
import re
from typing import NamedTuple

from . import arabic, meanings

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
    "\u06452": "m²", "\u0645²": "m²", "\u0643\u06452": "km²", "\u0643\u0645²": "km²",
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
# An Arabic square unit is read only beside a word for area. A price or a count can also be for each square metre.
_ARABIC_AREA = re.compile("\u0645\u0633\u0627\u062d|\u0645\u0633\u0637\u062d")
_ARABIC_RATIO = re.compile(
    "(?<![\u0621-\u064a])(?:\u0627\u0644)?(?:"
    "\u0633\u0639\u0631|\u062a\u0643\u0644\u0641[\u0629\u0647]|\u0643\u0644\u0641[\u0629\u0647]|\u0643\u062b\u0627\u0641[\u0629\u0647]|\u0645\u0639\u062f\u0644|\u0645\u0639\u062f\u0644\u0627\u062a|\u0639\u062f\u062f|\u0642\u064a\u0645[\u0629\u0647]?|[\u0627\u0623]\u0633\u0639\u0627\u0631|\u062a\u0643\u0627\u0644\u064a\u0641|\u0643\u062b\u0627\u0641\u0627\u062a|[\u0627\u0623]\u0639\u062f\u0627\u062f|[\u0627\u0625]\u064a\u062c\u0627\u0631|\u0633\u0643\u0627\u0646"
    ")(?![\u0621-\u064a])")
_AREA_OF = {"m": "m²", "km": "km²", "ft": "ft²", "mi": "mi²"}
# Beside these words a length or area is only half of the unit, such as a price per m².
_RATIOS = frozenset("cost density fare flow par per por price rate speed velocity".split())
_COMPOUND = frozenset({"m", "km", "ft", "mi", "m²", "km²", "ft²", "mi²", "ha", "acres", "m³", "kg", "kWh"})
_PEOPLE = frozenset("people persons pop population".split())
_NUMERIC = frozenset(("SmallInteger", "Integer", "BigInteger", "Single", "Double"))
_WRITTEN = re.compile(r"[(\[]\s*([^()\[\]\s](?:[^()\[\]]{0,38}[^()\[\]\s])?)\s*[)\]]\s*$")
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
_WHOLE_SHAPE = frozenset("""a acreage approximate as based boundary by calc calculated calculation computed derived drawn
    each feature from geometry gis in inside line measured of on polygon shape size software system the this total using""".split())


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
    if unit and arabic.is_arabic(last) and not _arabic_area(" ".join(before)):
        return ""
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
    if "within" in before and before[-1].isdigit():
        # Population within 5 km counts people.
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
    if words[-2] == "dist" and unit in LENGTHS and "_".join(words[:-1]) not in meanings.WHOLE:
        # A district is not measured in metres. Near_dist has a meaning of its own.
        words[-2] = "distance"
    # length_in_m
    return "_".join(words[:-2] if words[-2] == "in" and len(words) > 2 else words[:-1])


def _arabic_area(text):
    """Say whether an Arabic label is about an area, and not about a price or a count for each unit of area."""
    return bool(_ARABIC_AREA.search(text)) and not _ARABIC_RATIO.search(text)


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
        if unit in AREAS and arabic.is_arabic(alias) and _ARABIC_RATIO.search(alias):
            unit, alias = "", alias[:written.start()]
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


_AXES = frozenset("x y xx yy east north long lon lat utm xcoor ycoor xcoord ycoord coordx coordy pointx pointy easting northing eastings northings".split())


_GENERAL = frozenset("category classification code column count date description field identifier name no notes number remarks status type value".split())


_LINKING = frozenset("a an and are for in is of on the there this to whether".split())


def _translated(name, alias, written, exact=False, settled=False, plain="", numeric=False):
    """Translate an Arabic alias, unless the name says more. Exact and settled tell how sure the meaning of the name is.

    On a coordinate, the words for length and width mean longitude and latitude.
    """
    if not arabic.is_arabic(alias) or meanings.same_text(alias, name):
        return ""
    bare = alias.strip().removeprefix("\u0627\u0644")
    if bare in ("\u0637\u0648\u0644", "\u0639\u0631\u0636") and (coordinate(name) or name.casefold() in ("e", "n") or _AXES.intersection(word.rstrip("0123456789") for word in _words(name))):
        return ""
    # A few Arabic words have a second meaning that the name confirms, as in building_no or arrival_time.
    support = {*_words(name), *_words(written), *_words(plain)}
    if name.casefold().startswith("markaz"):
        # Markazname_ar is one word.
        support.add("markaz")
    if numeric and bare.startswith("\u0645\u0628\u0644\u063a"):
        # A number that begins with this word is an amount and not a reporter.
        support.add("amount")
    text = arabic.Label(alias).meaning_for(support)
    if not text:
        return ""
    if not exact and not kind_of(written) and (text.startswith("Number of ") and re.search(r" number$", written or plain) or text.startswith(("Area of ", "Percentage of ")) and not _OTHER_KIND.search(written or plain)):
        # The alias says how many, which share or how large. A name that ends in No leaves that open.
        return text
    said, known = ({word for word in _words(entry) if not word.isdecimal()} - _LINKING for entry in (text, written))
    clear = {word for word in _words(plain) if not word.isdecimal()} - _LINKING | known
    if any(word[:4] not in {other[:4] for other in said} for word in clear - _GENERAL - {"arabic", "english"}) and arabic.Label(alias).is_doubtful({*_words(name), *clear}):
        # Number of lanes, with an alias that also means number of routes, stays the number of lanes.
        return ""
    if len(re.split(r"[\s_]+", bare)) == 1 and clear - _GENERAL and not {word[:4] for word in clear} & {word[:4] for word in said}:
        # One word without a context can have another sense: discharge and drainage are the same word.
        return ""
    measures = [re.search(r"\b(?:square )?(?:feet|inches|miles|yards|meters|kilometers|centimeters|millimeters|hectares|acres)$", entry) for entry in (written, text)]
    if all(measures) and measures[0][0] != measures[1][0]:
        # The unit in the name and the unit in the alias contradict each other.
        return ""
    # The owner of the data wrote the alias to describe the field, so it wins where it says as much as the name.
    language = re.search(r" in (?:Arabic|English)$|, (?:19|20)\d\d$", written)
    if language and re.search(r" in (?:Arabic|English)$|, (?:19|20)\d\d$", text) and not text.endswith(language[0]):
        # The two contradict each other, so the alias was copied from another field.
        return ""
    if language and not said & {"date", "time"}:
        # Name in Arabic, with the alias "name of the hospital", is the name of the hospital in Arabic.
        known -= {"arabic", "english", "in"}
        written, text = written[:language.start()], text.removesuffix(language[0]) + language[0]
    numbered = re.search(r" \d{1,2}$", written)
    if numbered and known <= said and not known <= _GENERAL and not re.search(r"\d", text):
        # Battery_status2 stands beside battery_status1, with the same alias.
        text += numbered[0]
    if not written or known < said or known <= _GENERAL and not said <= _GENERAL or known == said and not re.search(r"\d", written):
        return text
    # A few English names have one fixed meaning: created_date is no date of construction, although the Arabic word has both.
    if exact or len(said) < len(known) and (settled or said < known):
        return ""
    return text


# Gov is a government and a governorate, and these names show neither.
_GOV = re.compile(r"gov(?:_?(?:cd|code|id|name|nm|no))?", re.I)
# A name of this form does not hold an area or a share.
_OTHER_KIND = re.compile(r"^(?:address|code|condition|date|identifier|name|phone|status|type)\b|\b(?:address|code|email|id|identifier|mobile|name|number|phone|status|type)$", re.I)
# The short words of a raw name and the names that say nothing.
_BARE = frozenset("attribute code column field layer".split())


def is_raw(label):
    """Say whether an alias is a path in a database or a word that fits any field."""
    return label.casefold() in _BARE or bool(re.fullmatch(r"\w+(?:\.\w+){2,}", label))


SOURCE = "source metadata"
# A join or a copy keeps the row number of its source under these names.
_COPIED_NUMBER = re.compile(r"(?:objectid|fid|oid)(?:_\d{1,2})+", re.I)
_ROW_ALIAS = re.compile(r"(?:object ?id|fid|oid)(?:_\d{1,2})*", re.I)
EARLIER_NUMBER = "Row number from an earlier source"

def is_copied_number(name):
    return bool(_COPIED_NUMBER.fullmatch(name.rpartition(".")[2]))


_ROW_NUMBER = "Row number assigned by ArcGIS"


def suggest(name, alias, ftype, cod_ab=False, inherited=None, alias_meaning=None, names=(), table=None, definition=""):
    """Prefer explicit shared meanings. Accept only an alias vetted by the caller.

    table is a meanings.Table of the whole layer. Without it, only the rules of this module apply.
    """
    column = name.casefold()
    if is_copied_number(name) and not definition and (not alias or alias == name or _ROW_ALIAS.fullmatch(alias.strip())) and not (inherited or {}).get("meaning") and ftype != "OID":
        return {"basis": "name rule", "role": "", "unit": "", "meaning": EARLIER_NUMBER}
    contextual = _boundary(column) if cod_ab else None
    hint = contextual or _general(column, ftype)
    shared = inherited or {}
    written, basis = table.meaning(name, ftype) if table else ("", "")
    # A name such as hay is an English word by chance, so only the rules for the name itself can outweigh an Arabic alias.
    certain, rule = meanings.Table.meaning(table, name, ftype) if table else ("", "")
    if arabic.is_arabic(alias) and "governorate" in arabic.Label(alias).words():
        # Gov is short for both.
        written, certain = (re.sub(r"\b([Gg])overnment\b", r"\1overnorate", entry) for entry in (written, certain))
    elif _GOV.fullmatch(name):
        written = certain = ""
    unit, date_role = table.detail(name) if table else ("", "")
    # Beside name_fr and name_ja, name_id holds the Indonesian name.
    role = "" if written.endswith(" in Indonesian") else hint.role or date_role
    repeats = meanings.same_text(alias_meaning, name)
    measure = shared.get("unit") or hint.unit or unit_of(name, alias, ftype, names) or (
        unit if ftype in _NUMERIC else "")
    if definition and {*_words(definition)} < {*_words(contextual.text if contextual else written if basis != meanings.READABLE else "")}:
        # Latitude says less than Latitude of the location.
        definition = ""
    choices = (
        (shared.get("meaning"), shared.get("basis") or "other map"),
        (definition, SOURCE),
        ("" if repeats else alias_meaning, "data source"),
        (_translated(name, alias, contextual.text if contextual else certain or hint.text, bool(contextual) or meanings.is_exact(name) or rule not in ("", "name rule", meanings.READABLE),
                     rule != meanings.READABLE, written, ftype in _NUMERIC) if table else "", meanings.ARABIC),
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
    if measure and origin in ("name rule", meanings.READABLE):
        # The unit has its own place.
        text = text.removesuffix(f" ({measure})")
    if ftype not in _TEMPORAL and role in _EVENT:
        role = ""
    if text or role or measure:
        return {"basis": origin, "role": role, "unit": measure, "meaning": text}
    return None


_KINDS = {
    # A name comes first: the name of the area is no size.
    "name": re.compile(r"names? of\b.*|name|.+ name", re.I), "code": re.compile(r"code (?:for|of)\b.*|.+ code", re.I),
    "share": re.compile(r"percentage\b.*|.+ percentage", re.I),
    "date": re.compile(r"(?:date\b|year of (?:the )?(?:birth|building|completion|construction|establishment|foundation|installation|issue|manufacture|opening|renovation|registration)).*|.*(?<!to )\bdate", re.I), "count": re.compile(r"number of .+", re.I),
    "size": re.compile(r"(?:area|length|width|height|depth) (?:of|in)\b.*|.+ (?:area|length|width|height|depth)", re.I),
}


def kind_of(meaning):
    """Return what a meaning says the values are, or an empty text where it leaves that open."""
    return next((kind for kind, form in _KINDS.items() if form.fullmatch(meaning)), "")


def at_odds(name, alias, data_type, table):
    """Return the meaning by the name and by the alias where both are clear and one is a date and the other a count.

    Most labels that share no word are synonyms, such as district and neighborhood, so only the kind of value counts.
    """
    if not arabic.is_arabic(alias) or arabic.is_arabic(name):
        return ()
    text = table.meaning(name, data_type)[0]
    kinds = kind_of(text), kind_of(arabic.Label(alias).meaning())
    if data_type == "String" and "size" in kinds:
        # A text holds no size, so a service area is a place.
        return ()
    return (text, _translated(name, alias, "", numeric=data_type in _NUMERIC)) if all(kinds) and kinds[0] != kinds[1] else ()


def allowed_by_values(meaning, field, extent=None):
    """Return a meaning that the stored values allow, or an empty text."""
    kind, numeric = kind_of(meaning), field["type"] in _NUMERIC
    low, high = field.get("range") or (None, None)
    labels = [str(label) for label, _ in field.get("values") or ()]
    ranged = numeric and high is not None
    if re.match(r"web link\b|link(?: (?:of|to)\b|$)", meaning, re.I) and (numeric or 0 < field.get("longest", 0) < 8 and not any("." in label for label in labels)):
        # No address is this short.
        return ""
    if re.match("row number (?:assigned|of the feature)", meaning, re.I) and field["type"] == "String" and "objectid" not in field["name"].casefold():
        return ""
    if meaning in (EARLIER_NUMBER, _ROW_NUMBER) and field["type"] != "OID" and (
            field.get("_each") is False):
        # A number that repeats, or that some records lack, counts no rows.
        return ""
    if kind == "name" and numeric and not (field.get("codes") or field.get("codes_omitted")) or kind in ("count", "size", "share", "name") and field["type"] in _TEMPORAL:
        return ""
    if meaning[:4].casefold() == "year" and kind == "date" and ranged and 0 < high < 1000:
        return ""
    if kind == "share" and re.search("complet", meaning, re.I) and (
            ranged and high > 100 or any(float(found[1]) > 100 for found in (re.fullmatch(r"(\d+(?:\.\d+)?) ?%", label.strip()) for label in labels) if found)):
        return ""
    if meaning in ("Easting", "Northing") and ranged and max(abs(low), abs(high)) <= 180 and (low, high) != (0, 0):
        # Values inside the extent of the layer in degrees show what they are.
        side = meaning == "Northing"
        inside = extent and extent[side] - 0.01 <= low and high <= extent[side + 2] + 0.01
        return ("Latitude" if side else "Longitude") if inside else ""
    return meaning


def coded_name(by_alias, by_name, field):
    """Explain a whole number under the name of something, such as 19 under name of the governorate, as its code.

    The name must say the same as the alias, or nothing that the tool can read.
    """
    def about(text):
        return {"governorate" if word == "government" else word for word in _words(text)} - {"of", "the"}

    subject = re.fullmatch(r"Name of the (?!.* in (?:Arabic|English)$)(.+)", by_alias)
    if (subject and field["type"] in ("SmallInteger", "Integer", "BigInteger") and field.get("range") and field["range"][0] >= 0
            and about(by_name) in (set(), about(by_alias))):
        return f"Code for the {subject[1]} (the source has no list of the codes)"
    return ""


def contradicted(unit, axis, limits):
    """Reject a unit that the stored values rule out: a latitude of 2,700,000 or a percentage kept as 0.4."""
    if not limits:
        return False
    low, high = limits
    if unit == "degrees" and axis:
        return max(abs(low), abs(high)) > (90 if axis == "latitude" else 360)
    return unit == "%" and 0 <= low and 0 < high <= 1
