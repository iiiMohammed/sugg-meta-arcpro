# SPDX-License-Identifier: Apache-2.0
"""Write a field meaning from its name, using word lists and published field standards only.

Every short form must be known. One unknown part leaves the meaning empty for the author.
"""
import re
from functools import lru_cache

from . import arabic
from .glossary import DETAILS, FOREIGN, KEYS, PLAIN, SHORT, STANDARDS, UNIT_VARIES, UNITS_OPEN, WHOLE

# The basis of a name that is already plain English. The author still has to say what it means.
READABLE = "field name"
ARABIC = "translated from Arabic"

_LANGUAGES = {
    "ar": "Arabic", "bn": "Bengali", "de": "German", "el": "Greek", "en": "English", "es": "Spanish", "fa": "Persian",
    "fr": "French", "he": "Hebrew", "hi": "Hindi", "hu": "Hungarian", "id": "Indonesian", "it": "Italian",
    "ja": "Japanese", "ko": "Korean", "nl": "Dutch", "pl": "Polish", "pt": "Portuguese", "ru": "Russian",
    "sv": "Swedish", "tr": "Turkish", "uk": "Ukrainian", "ur": "Urdu", "vi": "Vietnamese", "zh": "Chinese",
    "zht": "Traditional Chinese",
}
_DONE = frozenset("""approved arrived assigned built certified closed collected completed created deleted due edited ended
    entered expired filed installed issued inspected last loaded modified opened paid planted published received
    recorded registered removed reported resolved reviewed revised signed started submitted updated verified""".split())
_LEADING = {"average": "Average", "minimum": "Minimum", "maximum": "Maximum", "median": "Median", "total": "Total"}
_HEADS = frozenset("code count date description id identifier name number status type".split())
# These qualify the head that follows, so "start date" must not become "date of the start".
_QUALIFIERS = frozenset("""alternate begin common create current effective former end english exempt expiration expiry family final first full gross last
    legal local long main middle net next new old open original other parent preferred previous primary secondary short
    start sub target unique vacant valid ZIP""".split())
_UNITS = frozenset({"square feet", "square miles", "square meters", "square kilometers", "cubic feet per second",
                    "million gallons per day", "megawatts", "kilowatts", "megawatt-hours"} | set("acres centimeters feet hectares inches kilograms kilometers meters metres miles millimeters pounds tonnes tons".split()))
_ADJECTIVE = re.compile(r"(?!(?:hospital|animal|material|mineral|terminal|canal|signal|total|interval|meal|metal|journal)$).+(?:al|ed|ing|ive|ic|ary|ory|ous|able|ible|ual)"
                        r"(?<!building)(?<!crossing)(?<!parking)(?<!category)(?<!territory)(?<!history)(?<!factory)(?<!library)(?<!boundary)(?<!clinic)(?<!traffic)(?<!housing)(?<!filing)(?<!hearing)(?<!salary)(?<!topic)")


def _tokens(name):
    name = re.sub(r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])", " ", name)
    return re.findall(r"[^\W\d_]+|\d+", name.casefold())


# These turn up inside other words by chance: referring is not refer and ring, developmen is not develop men.
_NEVER_JOINED = frozenset("marsh men pack ring rout tend".split())


@lru_cache(maxsize=4096)
def _split(token):
    """Divide a joined word such as lastupdate. Return an empty tuple unless every part is a known word."""
    if len(token) < 6:
        return ()
    best = {0: ()}
    for end in range(1, len(token) + 1):
        for start in range(max(0, end - 16), end):
            part = token[start:end]
            # Two letters are too easy to find by chance, except the endings for an identifier and a code.
            known = (part in PLAIN and len(part) > 2 and part not in _NEVER_JOINED) or (part in SHORT and len(part) > 3) or (part == "id" and end == len(token))
            if start in best and known and (end not in best or len(best[start]) + 1 < len(best[end])):
                best[end] = (*best[start], part)
    found = best.get(len(token), ())
    return found if 1 < len(found) <= 4 else ()


def _expand(tokens):
    """Return English words and whether a short form was replaced, or None when a part is unknown."""
    words, changed = [], False
    for token in tokens:
        if token.isdecimal():
            words.append(token)
        elif token == "no" and words and token is tokens[-1]:
            words.append("number")
            changed = True
        elif re.fullmatch(r"\d+(?:st|nd|rd|th)", token):
            words.append(token)
        elif token in SHORT:
            words.append(SHORT[token])
            changed = True
        elif token in PLAIN or token in _READINGS or (len(token) > 5 and token[-1] == "s" and token[:-1] in PLAIN):
            words.append(token)
        else:
            parts = _split(token)
            if not parts:
                ending = next((e for e in _ENDINGS if token.endswith(e) and len(token) - len(e) > 3), "")
                start = token.removesuffix(ending)
                if not ending or start not in PLAIN and start not in SHORT:
                    return None
                parts = (start, _ENDINGS[ending])
            for part in parts:
                words.append(SHORT.get(part, part))
            changed = True
    return [w for i, w in enumerate(words) if not (w == "code" and i and words[i - 1].endswith(" code"))], changed


def language_of(labels):
    """Name the language of the labels of one table."""
    return _language({token for label in labels for token in _tokens(label)})


def speaks(label, language):
    """Say whether a label holds a word of this language that is no English one."""
    return any(token in FOREIGN[language]["words"] and token not in PLAIN and token not in SHORT for token in _tokens(label))


def is_english(label):
    """Say whether every word of a label is an English one."""
    return all(token in PLAIN or token in SHORT or token.isdecimal() for token in _tokens(label))


def _language(all_tokens):
    """Name the language of a table from words that belong to one language list only."""
    votes, shares = {}, {}
    for language, entry in FOREIGN.items():
        own = {t for t in all_tokens if t in entry["words"] and t not in PLAIN and t not in SHORT}
        votes[language] = sum(1 + (len(t) > 4) for t in own)
        shares[language] = len(own) / max(1, len(all_tokens))
    ranked = sorted(votes, key=votes.get, reverse=True)
    if votes[ranked[0]] >= 3 and shares[ranked[0]] >= 0.12 and votes[ranked[0]] > votes[ranked[1]]:
        return ranked[0]
    return ""


def _translate(tokens, language):
    entry = FOREIGN[language]
    units, known, front = [], False, ""
    for token in tokens:
        if token in entry["skip"]:
            continue
        word = entry["words"].get(token)
        if word is None:
            if not (token.isdecimal() or token in PLAIN or token in SHORT):
                return None
            word = SHORT.get(token, token)
        else:
            known = True
        if token in entry["before"]:
            front = f"{front} {word}".strip()
            continue
        units.append(f"{front} {word}".strip())
        front = ""
    if front:
        units.append(front)
    if not known or not units:
        return None
    if len(units) > 2 and not _HEADS.intersection((units[0], units[-1])):
        return None
    # nom_commune puts the head first. commune_nom already follows the English order.
    if entry["reverse"] and not (len(units) > 1 and units[-1] in _HEADS and units[0] not in _HEADS):
        units.reverse()
    return units


def _qualifies(word):
    return word in _QUALIFIERS or word.split()[0].isupper() or bool(_ADJECTIVE.fullmatch(word))


def _plural(text):
    if text.endswith(("s", "people", "children", "men", "staff", "population", "equipment", "ing")):
        return text
    return text[:-1] + "ies" if re.search(r"[^aeiou]y$", text) else text + ("es" if re.search(r"(?:ch|sh|x)$", text) else "s")


def _upper(text):
    return text[0].upper() + text[1:]


_NATURAL = frozenset("habitat land material rock roof soil surface vegetation volcano".split())


def _phrase(words, numeric, temporal):
    """Turn the words into a short definition."""
    year = ""
    # The short form zip already says code.
    words = [word for word, before in zip(words, ["", *words]) if not (before == "ZIP code" and word in ("code", "codes"))]
    if "percent" in words and any(w.isdecimal() and not re.fullmatch(r"(?:19|20)\d\d", w) for w in words):
        # The number can be a percentile, a bracket or an age, so the name alone does not say.
        return ""
    if words[0] == "no" and numeric and words[-1] != "vehicles" and (
            words[-1] == "people" or words[-1][:-1] in PLAIN and words[-1][-1] == "s" or words[-1][-3:] == "ies"):
        words = ["number", *words[1:]]
    if len(words) > 1 and (words[0] in ("no", "of", "per") or words[-1] == "per") or any(
            word == "no" and after != "data" and not after.isdecimal() for word, after in zip(words[1:], words[2:])):
        # No can mean none or number, per lacks what it divides, and a name that starts with of has lost its percent sign.
        return ""
    if any(b.isdecimal() and len(b) < 3 and a in ("count", "number") or a.isdecimal() and b == "of" for a, b in zip(words, words[1:-1])):
        return ""
    if len(words) > 1 and re.fullmatch(r"(?:19|20)\d\d", words[-1]):
        words, year = words[:-1], f", {words[-1]}"
    if len(words) > 2 and words[-1].isdecimal() and len(words[-1]) < 3:
        words, year = words[:-1], f" {int(words[-1])}"
    if any(w.isdecimal() for w in words):
        # A number inside the name can belong to either neighbour, so keep the order of the name.
        crowded = words[0].isdecimal() or year or any(a.isdecimal() and b.isdecimal() for a, b in zip(words, words[1:]))
        return "" if crowded else _upper(" ".join(words))
    if not numeric and {"minimum", "maximum"}.intersection(words):
        # In a text field, min can also mean lower case.
        return ""
    if len(words) > 1 and words[-1] in _LEADING:
        words = [words[-1], *words[:-1]]
    head, rest = words[-1], words[:-1]
    if words[-1] == "yes or no" and rest:
        return _upper(" ".join(rest)) + " (yes or no)" + year
    if words[0] in ("is", "has") and rest:
        return ("Whether this is " if words[0] == "is" else "Whether it has ") + " ".join(words[1:]) + year
    if words[0] == "number" and words[1:2] == ["of"] and (len(words) == 2 or words[2].isdecimal()):
        return ""
    if words[0] in ("number", "count") and len(words) > 1 and (
            numeric or words[0] == "count" or words[1] == "of" or re.search(r"[^su]s$|people$", words[-1])):
        return "Number of " + " ".join(words[2 if words[1] == "of" else 1:]) + year
    if words[0] == "number" and len(words) == 2 and words[1] not in ("code", "name", "prefix", "suffix", "text", "type"):
        # In a text field, num_bldg can be a building number or a count.
        return ""
    if words[0] == "percent" and len(words) > 1:
        return ("Percentage " if _qualifies(words[-1]) else "Percentage of ") + " ".join(words[2 if words[1] == "of" else 1:]) + year
    if words[0] in _LEADING and len(words) > 1:
        return " ".join((_LEADING[words[0]], *words[1:])) + year
    if rest and rest[-1] == "square" and head in _UNITS:
        head, rest = f"square {head}", rest[:-1]
    if len(rest) > 1 and rest[-1] == "per" and head in _UNITS:
        one = head[:-4] + "foot" if head.endswith("feet") else "inch" if head == "inches" else head.removesuffix("s")
        return f"{_upper(' '.join(rest))} {one}{year}"
    if rest and head in _UNITS and numeric:
        rest = rest[:-1] if len(rest) > 1 and rest[-1] == "in" else rest
        return f"{_upper(' '.join(rest))} in {head}{year}"
    joined = any(w in ("of", "and", "or", "per", "to", "by", "in", "on", "from", "for", "with", "at", "the", "date") for w in rest)
    if rest and not joined:
        if head in ("date", "time") and rest[-1] in _DONE:
            return f"{_upper(head)} {' '.join(rest)}{year}"
        if head in _DONE and temporal and head != "last":
            return f"Date {' '.join(words)}{year}"
        # Keep qualifiers beside the head: candidate last name is the last name of the candidate.
        kind = [head]
        while rest and _qualifies(rest[-1]):
            kind.insert(0, rest[-1])
            rest = rest[:-1]
        kind = " ".join(kind)
        if rest and rest[-1] in ("down", "up", "own"):
            return ""
        if rest and head in ("name", "abbreviation", "description", "status", "date"):
            return f"{_upper(kind)} of the {' '.join(rest)}{year}"
        if rest and head == "code":
            return f"{_upper(kind)} for the {' '.join(rest)}{year}"
        if rest and head in ("id", "identifier"):
            return f"{_upper(kind[:len(kind) - len(head)] + 'identifier')} of the {' '.join(rest)}{year}"
        if len(rest) > 1 and head in ("type", "category", "class") and rest[0] in ("primary", "secondary") and rest[1] in _NATURAL:
            # The first type of the volcano, but a type of primary school or primary election.
            return f"{_upper(rest[0])} {kind} of the {' '.join(rest[1:])}{year}"
        if rest and head in ("type", "category", "class"):
            return f"{_upper(kind)} of {' '.join(rest)}{year}"
        if rest and head == "count" and "occupied" in kind:
            return ""
        if rest and head == "count":
            return f"Number of {_plural(' '.join([*kind.split()[:-1], *rest]))}{year}"
        if rest and head == "percent":
            return f"Percentage of {' '.join(words[:-1])}{year}"
    return _upper(" ".join("identifier" if w == "id" else w for w in words)) + year


def same_text(meaning, name):
    """Say whether two labels differ only in case, spaces or punctuation."""
    return re.sub(r"[\W_]+", "", meaning or "").casefold() == re.sub(r"[\W_]+", "", name).casefold()


# These short forms have several readings. One of the words beside them decides.
_BESIDE = {
    "st": (("street", "name nm type typ prefix suffix num number no dir direction predir postdir addr address width"),
           ("state", "abbr abbrev abbreviation fips code cd")),
    "rd": (("road", "name nm type typ class width surface cond condition length id no num number status"),),
    "dist": (("district", "name nm id no num number nbr code council school police fire congressional senate tax zoning court"),
             ("distance", "buff buffer near nearest from to walk walking travel min max avg total ft feet miles km meters")),
    "sch": (("school", "name nm code id type dist district"),),
    "temp": (("temperature", "max min avg mean average maximum minimum air water surface high low"),),
    "mod": (("modified", "date dt by user time last"),),
    "sta": (("station", "name nm id no num number"),),
    "own": (("owner", "name nm id addr address city state st zip type cd code"),),
    "est": (("established", "yr year"),),
    "alt": (("altitude", "gps"),),
    "eff": (("efficiency", "energy heat heating fuel cooling lighting"),),
    "mw": (("megawatts", "capacity cap power output load generation installed peak demand rated nameplate solar wind total max min"),),
    "prev": (("prevalence", "crude adjusted adj"),),
    "strm": (("stream", "order ord nhd name nm"),),
    "us": (("US", """state states county counties dollar dollars census highway hwy route rte citizen citizens zip fips house
           senate senator congress district national income unemployment vacancy"""),
           ("upstream", "invert inv elev elevation node depth manhole mh diameter diam")),
    "ds": (("downstream", "invert inv elev elevation node depth manhole mh diameter diam"),),
    "inv": (("invert", "us ds up down elev elevation upstream downstream"),),
    "poc": (("people of color", "pop pct percent"),),
    "nam": (("name", "street county city place road owner school park state project"),),
}
_BESIDE = {short: tuple((word, frozenset(partners.split())) for word, partners in readings) for short, readings in _BESIDE.items()}
# School_dist is a district, but dist_school can be the distance to a school.
_BEFORE = {"dist": frozenset("council school police fire congressional senate tax zoning court".split())}
# Own_type is about the owner, but type_own is the kind of ownership.
_AFTER = {"own": _BESIDE["own"][0][1]}
_LENGTHS = frozenset("feet ft km m meters metres mi miles".split())
_READINGS = frozenset(word for readings in _BESIDE.values() for word, _ in readings)
_MONTHS = dict(zip("jan feb mar apr jun jul aug sep oct nov dec".split(),
                   "January February March April June July August September October November December".split()))
# Endings that are joined to a word, as in permitnum and parcelno.
_ENDINGS = {"num": "number", "no": "number", "nbr": "number", "nm": "name", "dt": "date", "yr": "year", "cd": "code", "type": "type"}


def _beside(tokens):
    """Replace a short form with several readings where a neighbour allows only one of them."""
    result = list(tokens)
    for place, token in enumerate(tokens):
        if token == "dist" and tokens[place + 1:place + 2] and tokens[place + 1] in _LENGTHS:
            # A distance is measured in metres, and a district is not.
            result[place] = "distance"
            continue
        near = {*set(tokens[max(0, place - 1):place]) - _AFTER.get(token, frozenset()), *set(tokens[place + 1:place + 2]) - _BEFORE.get(token, frozenset())}
        if token == "own" and near & {"its", "their", "his", "her", "our", "your"}:
            continue
        fitting = [word for word, partners in _BESIDE.get(token, ()) if near & partners]
        if len(fitting) == 1:
            result[place] = fitting[0]
        elif place and tokens[place - 1] == "fy" and len(token) == 2 and token.isdecimal():
            result[place] = ("20" if int(token) < 60 else "19") + token
    return result


@lru_cache(maxsize=4096)
def _whole_word(token):
    """Complete a word that a shapefile cut off at ten characters, when only one word begins with these letters."""
    if len(token) < 5 or token in PLAIN or token in SHORT:
        return ""
    found = {word for word in PLAIN if word.startswith(token)}
    # Plural and other endings of the shortest word are the same word.
    first = min(found, key=lambda word: (len(word), word), default="")
    return first if first and all(word in (first, first + "s", first[:-1] + "ies") for word in found) else ""


_CLOCK = {"mo": "Month", "dy": "Day", "hr": "Hour", "mn": "Minute", "sec": "Second"}


def is_exact(name):
    """Say whether the list of whole names holds this name."""
    return name.casefold() in WHOLE


class Table:
    """Hold what the column names of one table say about each other."""

    def __init__(self, names):
        folded = self.names = {name.casefold() for name in names}
        self.standards = [(title, entry["fields"]) for title, entry in STANDARDS.items()
                          if len(folded & entry["signature"]) >= entry["needs"]]
        # A lone name_id is an identifier. Beside name_fr and name_ja it is the Indonesian name.
        ends = {n[5:] for n in folded if n.startswith("name_")} & _LANGUAGES.keys() - {"id"}
        self.languages = _LANGUAGES if len(ends) > 2 else {k: v for k, v in _LANGUAGES.items() if k != "id"}
        bare = {re.sub(r"\W|_", "", n) for n in folded}
        self.months = _MONTHS if len(bare & _MONTHS.keys()) > 3 else {}
        self.clock = {**_CLOCK, "min": "Minute"} if bare & {"hr", "hour"} and bare & {"sec", "second"} else _CLOCK if len(bare & (_CLOCK.keys() | {"yr", "year", "sec"})) > 2 else {}
        written = [n for n in folded if arabic.is_arabic(n)]
        # A shapefile keeps ten bytes of a name, which is five Arabic letters.
        self.cut = bool(written) and max(len(n.encode()) for n in written) <= 10
        # Beside each other, the words for length and width can also be the longitude and the latitude.
        sides = {"\u0637\u0648\u0644", "\u0639\u0631\u0636"}
        self.sides = sides if sides <= {n.removeprefix("\u0627\u0644") for n in written} else frozenset()
        self.forecasts = sum(n.endswith("_fy") for n in folded) > 1 or bool({"totpop_fy", "totpop_cy"} & folded)
        self.language = language_of(names)

    def detail(self, name):
        """Return the unit and date role that a recognized standard documents for a field."""
        for title, fields in self.standards:
            units, roles = DETAILS.get(title, ({}, {}))
            if name.casefold() in fields:
                return units.get(name.casefold(), ""), roles.get(name.casefold(), "")
        return "", ""

    def without_unit(self, name):
        """Say whether a recognized standard defines this field as something without a unit."""
        name = name.casefold()
        title = next((title for title, fields in self.standards if name in fields), None)
        return bool(title) and title not in UNITS_OPEN and not self.detail(name)[0] and name not in UNIT_VARIES.get(title, ())

    def documented_key(self, name):
        """Say whether a recognized standard names this field as the identifier of a record."""
        return any(name.casefold() in KEYS.get(title, ()) for title, _ in self.standards)

    def spelled_out(self, name):
        """Return the name in full English words, to screen a short or foreign label for personal data."""
        if arabic.is_arabic(name):
            return self._arabic(name).words()
        whole = WHOLE.get(name.casefold(), "")
        if whole.startswith("User who"):
            return whole
        tokens = _tokens(name)
        words = _translate(tokens, self.language) if self.language else None
        if not words:
            words = (_expand(self._resolved(name, tokens)) or ([],))[0]
        return " ".join(words)

    def _arabic(self, name):
        """Read an Arabic name. Only a name that fills a shapefile column can be cut off."""
        return arabic.Label(name, self.cut and len(name.encode()) > 8)

    def _resolved(self, name, tokens):
        """Replace short forms that a neighbour explains, and a last word that a shapefile cut off."""
        # 1st is an ordinal number, but the end of addr1_st is a street.
        tokens = _beside(re.sub(r"(?<!\S)(\d+) (st|nd|rd|th)(?!\S)", lambda found: found[1] + found[2] if
                                found[1] + found[2] in name.casefold() else found[0], " ".join(tokens)).split())
        if len(name) == 10 and tokens and tokens[-1] == name[-len(tokens[-1]):].casefold():
            tokens = [*tokens[:-1], _whole_word(tokens[-1]) or tokens[-1]]
        return tokens

    def meaning(self, name, data_type):
        """Return (meaning, basis) or two empty strings."""
        key = name.casefold()
        if arabic.is_arabic(name):
            if key.removeprefix("\u0627\u0644") in self.sides:
                return "", ""
            text = self._arabic(name).meaning_for(frozenset()) or (arabic.cut_start(name) if self.cut and len(name.encode()) > 7 else "")
            return (text, ARABIC) if text else ("", "")
        for title, fields in self.standards:
            if key in fields:
                return fields[key], title
        if key in WHOLE:
            return WHOLE[key], "name rule"
        if key.strip("_") in self.months:
            return self.months[key.strip("_")], "name rule"
        if key in ("x", "y") and {"x", "y"} <= self.names:
            return f"{key.upper()} coordinate of the location", "name rule"
        if key[-2:] in ("_l", "_r") and key[:-1] + "lr".replace(key[-1], "") in self.names and f"{key[:-1]}h" not in self.names:
            text, basis = Table.meaning(self, name[:-2], data_type)
            if text and basis in ("name rule", READABLE):
                return f"{text} on the {'left' if key[-1] == 'l' else 'right'} side", "name rule"
        if key[:2] in ("l_", "r_") and f"{'r' if key[0] == 'l' else 'l'}{key[1:]}" in self.names and len(key) > 4:
            text, basis = Table.meaning(self, name[2:], data_type)
            if text and basis in ("name rule", READABLE):
                return f"{text} on the {'left' if key[0] == 'l' else 'right'} side", "name rule"
        if key.strip("_") in self.clock:
            return self.clock[key.strip("_")], "name rule"
        if key.endswith("_fy") and (self.forecasts or key[:-2] + "cy" in self.names):
            # Esri demographic layers mark their five-year forecasts with FY. The year is not in the name.
            return "", ""
        numeric = data_type in ("SmallInteger", "Integer", "BigInteger", "Single", "Double")
        temporal = data_type in ("Date", "DateOnly", "TimestampOffset")
        tokens = _tokens(name)
        if not tokens or len(tokens) > 7 or tokens[0].isdecimal():
            return "", ""
        base, _, ending = key.rpartition("_")
        # gender_ar is the Arabic text when gender or gender_en stands beside it.
        paired = data_type == "String" and ending == tokens[-1] and (
            {base, f"{base}_en"} & self.names - {key} or ending == "en" and self.names & {f"{base}_{c}" for c in _LANGUAGES.keys() - {"en", "id"}})
        if len(tokens) > 1 and tokens[-1] in self.languages and (paired or tokens[-2] in ("name", "label", "title")):
            start = _expand(tokens[:-1])
            if start:
                return f"{_upper(' '.join(start[0]))} in {_LANGUAGES[tokens[-1]]}", "name rule"
        if self.language:
            words = _translate(tokens, self.language)
            if words:
                text = _phrase(words, numeric, temporal)
                if text and not same_text(text, name):
                    return text, f"translated from {self.language}"
        found = _expand(self._resolved(name, tokens))
        if not found:
            return "", ""
        text = _phrase(found[0], numeric, temporal)
        if not text:
            return "", ""
        return text, READABLE if same_text(text, name) else "name rule"
