# SPDX-License-Identifier: Apache-2.0
"""Explain a field from the title of its table, the other column names and ordinary English words.

These rules fill what the name alone leaves empty. One unknown part still leaves the meaning empty.
"""
import re
from bisect import bisect_left
from functools import lru_cache

from . import arabic, meanings
from .glossary import PLAIN, SHORT
from .words import FIRST, OFTEN, OTHER, RARE, THREE

# Where a meaning comes from.
COLUMNS = "column names"
TITLE = "table title"
VALUES = "values"

_NUMBERS = frozenset(("SmallInteger", "Integer", "BigInteger", "Single", "Double"))
_FREQUENT = FIRST | OFTEN
_ORDINARY = _FREQUENT | OTHER
# The parts of a joined word. These words and names of places turn up inside other words by chance.
_PARTS = (_FREQUENT - set("able bill borough fold land not noun ported stone ville ways wood".split())) | {w for w in PLAIN if len(w) > 2 and w not in ("not", "noun")}
_ROADS = frozenset("avenue bikeway bridge close drive lane park road street way".split())
_SMALL = frozenset("a an and as at by for from if in into is no not of on onto or per so than the then to up vs with within without".split())
# In a name that is a whole sentence or question, these are words and no short forms.
_SPOKEN = frozenset("""all am any are be been but can could did do does get go got had has have he her his how i it its me must my off our out
    she should they us use was way we were what when where which who why will would you your""".split())
_MONTHS = """January February March April May June July August September October November December""".split()
_MONTH_OF = {spelling.casefold(): month for month in _MONTHS for spelling in (month, month[:3])}
_DAYS = {day[:3].casefold(): day for day in "Monday Tuesday Wednesday Thursday Friday Saturday Sunday".split()}
_SITES = {"facebook": "Facebook", "instagram": "Instagram", "linkedin": "LinkedIn", "twitter": "Twitter", "youtube": "YouTube"}
# A field with one of these names says what it holds, but not of what. The title can settle that.
_GENERAL = {
    "address": "Address of", "capacity": "Capacity of", "category": "Category of", "code": "Code of", "condition": "Condition of",
    "description": "Description of", "id": "Identifier of", "image": "Image of", "location": "Location of",
    "material": "Material of", "name": "Name of", "notes": "Notes about", "number": "Number of", "owner": "Owner of",
    "photo": "Photo of", "purpose": "Purpose of", "reference": "Reference of", "status": "Status of", "title": "Title of",
    "type": "Type of", "website": "Website of",
}
# A title with one of these words names a study or a division of it, and not the thing that one row describes.
_STUDIES = frozenset("analytics by census per statistics survey".split())
# These words of a title describe the dataset.
_DATASET = frozenset("""areas boundaries boundary current data dataset details directory existing index information inventory lines
    list location locations map maps points polygons proposed records register table""".split())
_MEASURED_IN = frozenset("census observations readings statistics survey".split())
_RELATING = frozenset("affecting along around between during inside involving near outside over since under".split())
_NO_RECORD = frozenset("""days details births cases counts costs deaths earnings emissions estimates expenses facilities figures incomes
    indicators levels losses measures metrics names numbers premises prices projections rates results sales scores
    starts totals trends vaccinations values statistics works done wales rapids resources goods headquarters customs barracks""".split())
_PEOPLE = frozenset("""applicant artist beneficiary candidate child children client contact councillor customer doctor driver employee engineer
    farmer homeowner inspector judge landowner manager member nurse officer owner parent passenger patient people person personnel
    prisoner pupil refugee resident staff student supervisor taxpayer teacher technician tenant user victim visitor volunteer voter
    worker""".split())
_SHARES = frozenset("average change growth income mean median percent percentage proportion rate rates share density expectancy unemployment".split())
_COUNTED_PEOPLE = frozenset("female inhabitants male men people persons population residents women".split())
_LISTING = frozenset("roster data dataset details directory index information list lists records register table".split())
_NAME_PARTS = frozenset("birth family first former full given known last legal maiden middle of preferred the".split())
_ABOUT_PEOPLE = frozenset("bio biography email headshot image images img name names phone photo photos picture pictures portrait surname".split())
_DRAINS = {"dsil": "downstream invert level", "gl": "ground level", "il": "invert level", "mh": "manhole", "sl": "surface level",
           "usil": "upstream invert level"}
# Short forms with one published reading.
_FORMS = {
    "annum": "year", "atm": "ATM", "cctv": "CCTV", "dbm": "dBm", "eastings": "eastings", "etc": "and others", "excl": "excluding",
    "exceedances": "exceedances", "fte": "full-time equivalent", "idaci": "income deprivation affecting children index",
    "idaopi": "income deprivation affecting older people index", "imd": "index of multiple deprivation", "incl": "including",
    "lcl": "lower confidence limit", "lga": "local government area", "lsoa": "lower super output area",
    "lsoas": "lower super output areas", "msoa": "middle super output area", "northings": "northings",
    "rssi": "received signal strength", "sme": "small or medium-sized enterprise", "ssid": "network name", "ucl": "upper confidence limit", "uk": "UK",
    "ulev": "ultra-low emission vehicle", "uprn": "unique property reference number", "vcse": "voluntary, community and social enterprise",
}
_POLLUTANTS = {
    "ch4": "CH4 (methane)", "co": "CO (carbon monoxide)", "co2": "CO2 (carbon dioxide)", "nh3": "NH3 (ammonia)", "no2": "NO2 (nitrogen dioxide)", "no3": "NO3 (nitrate)",
    "nox": "NOx (nitrogen oxides)", "o3": "O3 (ozone)", "pm1": "PM1 (fine particles)", "pm10": "PM10 (particles up to 10 micrometres)",
    "pm25": "PM2.5 (particles up to 2.5 micrometres)", "so2": "SO2 (sulfur dioxide)",
}
# These are also a second number, a county or a project manager, so the table must be about the air and the rest of the
# name about a measurement.
_UNSURE = frozenset(("co", "no2", "no3", "pm1"))
# These are measured in air only. Ammonia, carbon dioxide and methane are measured in water and soil too.
_AIR_ONLY = frozenset(("nox", "o3", "pm10", "pm25", "so2"))
_WATER = frozenset("""alkalinity aquifer borehole bod cod conductivity ec groundwater hardness lake nh4 orp ph po4 river salinity sediment
    sewage so4 soil spring stream tds tss turbidity wastewater water well wells""".split())
_AIR = frozenset("air concentration emission emissions ozone pollutant pollutants pollution".split())
_MEASURING = frozenset("""annual aqi average avg concentration daily emission emissions hour hourly index level max maximum mean median min
    minimum ppb ppm ug ugm3 value yearly""".split())
_UNITS = {"hrs": "hours", "kg": "kg", "kv": "kV", "kva": "kVA", "kwh": "kWh", "mins": "minutes", "mva": "MVA", "mw": "MW", "mwh": "MWh"}
# These have too many readings, whatever stands beside them.
_PART_OF_PEOPLE = frozenset("families female females head heads households male males men women".split())
_EVENTS = frozenset("""accidents admissions arrests births cancer cases claims crashes crimes deaths diseases hospital infections injuries mortality
    offences offenses tests trips vaccinations victims visits""".split())
_EARNERS = frozenset("capita earner families family household households hh median personal".split())
_UNCLEAR = frozenset("add ads com con dig doe inc ind prop rat rid str".split())
# A title can hold a word that begins with these letters by chance.
_SEVERAL = frozenset("appr assn auth cert comm comme cont contr corr dept desc dist exam prep pres prod prop prov subs".split())
_ONS = {
    "cauth": "combined authority", "ctry": "country", "la": "local authority", "lad": "local authority district",
    "lsoa": "lower super output area", "ltla": "lower tier local authority", "msoa": "middle super output area", "oa": "output area",
    "pcon": "parliamentary constituency", "rgn": "region", "utla": "upper tier local authority", "wd": "ward",
}
_ONS_KINDS = {"cd": "code", "nm": "name", "nmw": "name in Welsh"}
_ONS_SOURCE = "Office for National Statistics names"
_TIGER = {
    "aland": "Land area", "awater": "Water area", "blockce": "Census block code", "countyfp": "County code (FIPS)",
    "funcstat": "Functional status", "intptlat": "Latitude of the internal point", "intptlon": "Longitude of the internal point", "mtfcc": "MAF/TIGER feature class code", "namelsad": "Name with legal or statistical type",
    "placefp": "Census place code (FIPS)", "placens": "Place code (GNIS)", "statefp": "State code (FIPS)", "tractce": "Census tract code",
}
_WORDED = frozenset("address city class desc description district name remarks street title type".split())
_TIGER_SOURCE = "US Census TIGER/Line names"
_YES_NO = re.compile(r"(.+?)_(?:yes_no|y_n)")
_YEAR = re.compile(r"(?:19|20)\d\d")
# A stem such as earl or distr is a word cut short, unless one of these endings makes it a word of its own.
_ENDINGS = re.compile("e?s|e?d|ing|e?r|ly")
_COMPLETE = sorted(word for word in FIRST | PLAIN if len(word) > 4)


# The last word of a name that a shapefile cut after ten letters is nearly always one of these.
_TAILS = frozenset("""address agency altitude amount basin block boundary building capacity category census city classification
    code comments commissioner company condition connection construction contractor coordinate cost county datum density department depth
    description designation destination diameter dimension direction discharge distance district division drainage easement electric
    elevation equipment facility feature frequency frontage function geology geometry hydrology improvement
    information inspection installation intersection jurisdiction landmark latitude length location longitude maintenance management
    manufacturer material maximum measurement method minimum municipality neighborhood number operator operation parcel percentage perimeter
    permit population position precipitation pressure priority product program project projection property province purchase purpose
    quality quantity railroad rainfall reason reference region registration remarks replacement residential restriction revision
    route school season section segment sequence service source square station status street structure subdivision
    subtype surface survey symbol system temperature terrain territory thickness topography township tract traffic treatment type units utility
    valuation value vegetation velocity version vertical village volume watershed weight width zoning""".split())
# A cut word can also be one of these: manag is management or manager.
_PERSON_TAILS = frozenset("commission committee constructor contract director distribution inspector manager operations producer production surveyor".split())
_SHORT_TAILS = {"na": "name", "nam": "name", "ty": "type", "cod": "code", "dat": "date"}
_CARDINALS = {"nor": "north", "sou": "south", "eas": "east", "wes": "west", "north": "north", "south": "south", "east": "east", "west": "west"}
_SIDES = {"n": "north", "e": "east", "s": "south", "w": "west", "ne": "northeast", "nw": "northwest", "se": "southeast", "sw": "southwest"}


@lru_cache(maxsize=4096)
def _tail(token):
    """Complete the last word of a cut name when only one common word begins with it."""
    if token in ("acre", "acres"):
        return token
    if len(token) < 3 or token in _SEVERAL or token in _FREQUENT or token in PLAIN or token in SHORT:
        return ""
    found = [word for word in _TAILS | _PERSON_TAILS if word.startswith(token)]
    other = [word for word in _FREQUENT if word.startswith(token) and len(word) > len(token) + 1 and _singular(word) not in found] if len(token) < 5 else []
    return found[0] if len(found) == 1 and not other else ""


def _is_cut(token):
    """Say whether a word looks like the start of a much more common one, as earl does in earl_year."""
    if token in PLAIN or token in _FREQUENT:
        return False
    start = bisect_left(_COMPLETE, token)
    return any(word != token and word.startswith(token) and len(word) - len(token) < 4 and not _ENDINGS.fullmatch(word[len(token):])
               for word in _COMPLETE[start:start + 5])


def _is_word(token):
    return token in PLAIN or token in THREE or (token in _ORDINARY or token in RARE) and not _is_cut(token)


def _full_year(digits):
    return digits if len(digits) == 4 else ("20" if int(digits) < 40 else "19") + digits


def _pieces(name):
    return re.findall(r"[^\W_]+", re.sub("(?i)(pm)2_5(?!\\d)", r"\g<1>25", name))


_IRREGULAR = {"analyses": "analysis", "buses": "bus", "leaves": "leaf", "news": "news", "series": "series", "shelves": "shelf", "species": "species"}


def _singular(word):
    if word in _IRREGULAR or word.endswith("ics"):
        return _IRREGULAR.get(word, word)
    if word.endswith(("ss", "us", "is")):
        return word
    for ending, single in (("ies", "y"), ("sses", "ss"), ("ches", "ch"), ("shes", "sh"), ("xes", "x"), ("s", "")):
        if word.endswith(ending):
            return word.removesuffix(ending) + single
    return word


def _title_parts(title):
    return re.split(r"\s+[\u2014\u2013-]\s+|[:|()]", title)


def _record(title):
    """Return what one row is, when exactly one part of the title ends in a plural noun."""
    if _STUDIES.intersection(meanings._tokens(title)):
        return ""
    found = set()
    # Parks & Trails names two things, and so does Schools, Libraries.
    for part in _title_parts(re.sub(r"[&/+;]|,(?=\s*[^\W\d])", " and ", title)):
        words = [word for word in meanings._tokens(part) if not word.isdecimal()]
        if "and" in words or "of" in words:
            # Areas of concern holds only some areas, and a public right of way is no right.
            continue
        end = next((i for i, word in enumerate(words) if i and word in _SMALL | _RELATING), len(words))
        words, place = words[:end], False
        while words and (words[-1] in _DATASET or words[-1] in _MONTH_OF):
            place = words.pop() in ("boundaries", "boundary", "location", "locations", "records")
        if not 0 < len(words) < 4 or any(word not in _ORDINARY and word not in PLAIN for word in words):
            continue
        last = _singular(words[-1])
        if place and last in _PEOPLE:
            # Driver locations and tenant boundaries hold places.
            continue
        if words[-1] in _NO_RECORD or {"row", "united"} & set(words):
            continue
        if last != words[-1] and (last in _ORDINARY or last in PLAIN):
            found.add(" ".join([*words[:-1], last]))
        elif last == words[-1] and place and last not in _PEOPLE and len(words) < 3 and not re.search("(?:al|ic|ing|age|ment|ed)$", last):
            found.add(" ".join(words))
    return found.pop() if len(found) == 1 else ""


def lists_people(title):
    """Say whether each row is a person: Employees, Staff list or Members of the club, but not Housing for staff."""
    if {"by", "per"} & set(meanings._tokens(title)):
        # Each row of Residents by ward is a ward.
        return False
    for part in _title_parts(title):
        words = [word for word in meanings._tokens(part) if word.isascii() and word.isalpha()]
        end = next((i for i, word in enumerate(words) if i and word in _SMALL and word != "and"), len(words))
        groups = " ".join(words[:end]).split(" and ")
        for group in groups:
            words = group.split()
            while len(words) > 1 and (words[-1] in _LISTING or words[-1] in _MONTH_OF):
                words.pop()
            if words and (words[-1] in _PEOPLE or _singular(words[-1]) in _PEOPLE):
                return True
    return False


def _divide(token):
    """Divide dateofdeath into date, of and death, when only one shortest way exists."""
    if len(token) < 7 or token in _ORDINARY or token in RARE or token in PLAIN:
        return []
    found = []

    def go(rest, parts):
        if not rest:
            found.append(parts)
        elif len(parts) < 5 and len(found) < 40:
            for end in range(len(rest), 1, -1):
                part, after = rest[:end], rest[end:]
                if part in _PARTS or part in ("of", "in") and parts and after or (
                        part == "no" and (not after or not parts and after.startswith("of"))) or part == "num" and not parts and after[-1:] == "s" or part == "id" and parts and not after:
                    go(after, [*parts, part])

    go(token, [])
    shortest = min(map(len, found), default=0)
    best = [parts for parts in found if len(parts) == shortest]
    return best[0] if len(best) == 1 and shortest > 1 else []


def _joined_years(tokens):
    """Join 2020 and 21 to one period, and 100 and 000 after per to one number."""
    result = []
    for token, after in zip(tokens, [*tokens[1:], ""]):
        last = result[-1] if result else ""
        # Pop_2020_65_plus is about people over 65, so two digits must name the next year. Visits_2010_11 can be a month,
        # and survey_2019_20_05 is none of both.
        if _YEAR.fullmatch(last) and (_YEAR.fullmatch(token) and token > last or len(token) == 2 and token.isdecimal() and int(token) > 12 and not after.isdecimal() and (
                int(token) == (int(last) + 1) % 100)):
            result[-1] = f"{last}-{token}"
        elif token == "000" and last.isdecimal() and result[-2:-1] == ["per"]:
            result[-1] = f"{last},000"
        else:
            result.append(token)
    return result


class Table(meanings.Table):
    """Add what the title, the other columns and the values say to the rules for one name.

    A title that cannot stand in an English text is not shown, but it can still say that the rows are people.
    """

    def __init__(self, names, title="", shown=True):
        names = list(names)
        super().__init__(names)
        # A layer inside a group is named Group\Layer.
        self.title = " ".join((title or "").rsplit("\\", 1)[-1].split())
        self.people = lists_people(self.title)
        if not shown:
            self.title = ""
        self.record = "" if self.language else _record(self.title)
        self._title_words = set(meanings._tokens(self.title))
        # A table of things, such as Mile markers or Parcels by ward, holds no single measure.
        self._things = self.record or not _MEASURED_IN & self._title_words and any(
            _singular(word) != word and _singular(word) in _ORDINARY for word in {*meanings._tokens(re.split(r"\b(?:by|per)\b", self.title, flags=re.I)[0])} - _NO_RECORD - _DATASET)
        self._words = self._title_words.union(*map(meanings._tokens, names))
        days = [found for found in (re.fullmatch(r"(\d{1,2})_(\d{1,2})_((?:19|20)\d\d)", name) for name in self.names) if found]
        first, second = (max((int(day[i]) for day in days), default=0) for i in (1, 2))
        # 04_05_2020 has two readings, so another column must show which number is the day.
        self._day_first = None if len(days) < 3 or (first > 12) == (second > 12) else first > 12
        self._monthly = self._has_months()
        # 1939 beside 1940_49 is a period of building.
        decades = any(re.fullmatch(r"(?:19|20)\d\d_\d\d", name) and (int(name[:4]) + 1) % 100 != int(name[5:]) for name in self.names)
        self._yearly = not decades and sum(bool(re.fullmatch(r"(?:19|20)\d\d(?:_\d\d)?", name)) for name in self.names) > 2
        ages = {int(name) for name in self.names if re.fullmatch(r"\d{1,3}", name) and int(name) < 121}
        # Trees and buildings have ages too.
        people = bool(_COUNTED_PEOPLE & self._title_words) and "%" not in self.title and not _SHARES & self._title_words
        # The number of women aged 45 needs that word too.
        people = people and not {"female", "females", "male", "males", "men", "women"} & self._title_words
        self._ages = people and len(ages) > 19 and max(ages) - min(ages) < len(ages) + 2
        self._age_groups = self._ages or people and bool({"age", "ages"} & self._title_words) and (
            sum(bool(self._ages_of(name)) for name in self.names) > 2)
        # Age_5_9 beside age_10_14 counts people, unless the title is about something else.
        self._aged = sum(bool(re.fullmatch(r"(?:age|aged|ages)_?\d{1,2}_\d{1,3}", name)) for name in self.names) > 2 and bool(
            {"asian", "black", "families", "females", "households", "males", "med_age", "median_age", "pop", "population", "white"} & self.names) and (
            "%" not in self.title and not self._title_words & (_SHARES | _EVENTS | _PART_OF_PEOPLE))
        pieces = {piece for name in self.names for piece in _pieces(name)}
        # Ch4 beside ch1 and ch3 is a channel, and pm10 beside pm11 is an hour.
        numbered = {found[1] for found in (re.fullmatch(r"([a-z]+)\d+", piece) for piece in pieces - _POLLUTANTS.keys() - {"pm2", "pm4"}) if found}
        if "am" in numbered:
            numbered.add("pm")
        self._known_gases = {gas for gas in _POLLUTANTS if gas.rstrip("0123456789") not in numbered or gas.isalpha()}
        self._air = bool(_AIR & self._words or _AIR_ONLY & self._known_gases & pieces) and not _WATER & (self._words | pieces)
        self._arabic_table = arabic.is_arabic(title) or any(map(arabic.is_arabic, names))
        self._drains = bool({"culvert", "drainage", "manhole", "sewer", "stormwater"} & self._words) or {"il", "sl"} <= self.names

    def _has_months(self):
        """Say whether the columns are months of a year. Jan_01, jan_02 or jan_31, feb_28 can be days."""
        found = [self._month(name).split() for name in self.names if self._month(name)]
        if any(re.search(r"\D(?:19|20)\d\d$", name) for name in self.names if self._month(name)):
            return len(found) > 2
        order = [int(year) * 12 + [*_MONTHS].index(month) for month, year in found]
        # Jan_05, feb_09 and mar_08 are days.
        return len({month for month, _ in found}) > 2 and max(order) - min(order) < 4 * len(order) and any(int(year) % 100 not in (1, 28, 29, 30, 31) for _, year in found)

    @staticmethod
    def _month(name):
        found = re.fullmatch(r"([a-z]{3,9})_?((?:19|20)?\d\d)", name)
        if not found or found[1] not in _MONTH_OF:
            return ""
        return f"{_MONTH_OF[found[1]]} {_full_year(found[2])}"

    @staticmethod
    def _ages_of(name):
        found = re.fullmatch(r"(\d{1,2})_(\d{1,3})", name)
        return (int(found[1]), int(found[2])) if found and int(found[1]) < int(found[2]) < 121 else ()

    def _sides(self, key):
        """Explain inv_n and size_n, where a manhole has a pipe on several sides."""
        start, _, side = key.rpartition("_")
        if side in _CARDINALS and start in ("dim", "dimension", "distance", "length", "setback", "width") and (
                len({_CARDINALS[other] for other in _CARDINALS if f"{start}_{other}" in self.names}) > 2):
            return f"{meanings._upper(start if start != 'dim' else 'dimension')} on the {_CARDINALS[side]} side"
        if side not in _SIDES or sum(f"{start}_{other}" in self.names for other in _SIDES) < 3:
            return ""
        whole = {"inv": "Invert elevation", "invert": "Invert elevation", "size": "Pipe size", "sz": "Pipe size", "pipe_size": "Pipe size",
                 "drop_inv": "Invert elevation of the drop pipe", "drop_sz": "Size of the drop pipe", "drop_size": "Size of the drop pipe"}.get(start, "")
        if {"inv", "invert"} & {name.rpartition("_")[0].removeprefix("drop_") for name in self.names} and whole:
            return f"{whole} on the {_SIDES[side]} side"
        return ""

    def _paired_language(self, name):
        """Read name_a beside name_e, where the last or first letter stands for Arabic and English."""
        key = name.casefold()
        for ends in (("_a", "_e"), ("_ar", "_en"), ("_ara", "_eng"), ("_arb", "_eng")):
            for end, language in zip(ends, ("Arabic", "English")):
                if key.endswith(end) and not (ends[0] == "_a" and not self._arabic_table and key[:-2].rpartition("_")[2] not in _WORDED) and not (
                        ends[0] == "_a" and {key[:-2] + "_b", key[:-2] + "_c", key[:-2] + "_d"} & self.names) and (all(key[:-len(end)] + other in self.names for other in ends) or (
                        self._arabic_table and key.endswith("_name" + end))):
                    read = super().meaning(name[:-len(end)], "String")[0] or self._read(name[:-len(end)])
                    read = read if "government" in key else re.sub(r"\b([Gg])overnment\b", r"\1overnorate", read)
                    return f"{meanings._upper(read)} in {language}" if read else ""
        for ends in (("a", "e"), ("ar", "en"), ("a_", "e_"), ("ar_", "en_")):
            for start, language in zip(ends, ("Arabic", "English")):
                if key.endswith("name") and key.startswith(start) and key[len(start):] == "name" and (
                        self._arabic_table or all(other + "name" in self.names for other in ends)):
                    return f"Name in {language}"
                between = f"_{start.rstrip('_')}_name"
                if key.endswith(between) and not (between == "_a_name" and key[:-7] + "_b_name" in self.names) and (self._arabic_table or all(key[:-len(between)] + f"_{other.rstrip('_')}_name" in self.names for other in ends)):
                    read = self._read(key[:-len(between)] + "_name") or super().meaning(key[:-len(between)] + "_name", "String")[0]
                    read = read if "government" in key else re.sub(r"\b([Gg])overnment\b", r"\1overnorate", read)
                    return f"{meanings._upper(read)} in {language}" if read else ""
        return ""

    def _series(self, key, numeric):
        """Explain one of several columns that are named after a date, a month, a year or an age."""
        side = self._sides(key)
        if side:
            return side
        found = re.fullmatch(r"([xy])_?([1-9])", key)
        if found and {f"x{key[1:]}", f"y{key[1:]}"} <= self.names:
            return f"{found[1].upper()} coordinate {found[2]}"
        if key == "z" and {"x", "y"} <= self.names:
            return "Z coordinate of the location"
        if key in ("n", "e") and {"n", "e"} <= self.names and not {"s", "w"} & self.names and numeric:
            return "Northing" if key == "n" else "Easting"
        found = re.fullmatch(r"([a-z]{1,3}\d{1,2})_([a-z].*[a-z)_])", key)
        if found and not found[1].startswith(("cy", "fy", "pm", "pop", "yr")) and sum(bool(re.match(rf"{re.escape(found[1].rstrip('0123456789'))}\d{{1,2}}_[a-z]{{3}}", other)) for other in self.names) > 2:
            # Cp10_flow_index beside cp1_zinc and cp2_lead is number 10 in a list of the source.
            read = self._read(found[2].strip("_"))
            if read:
                return f"{meanings._upper(read)} ({found[1].upper()})"
        found = re.fullmatch(r"(?:age|aged|ages)_?(\d{1,2})_(\d{1,3})", key)
        if found and self._aged and int(found[1]) < int(found[2]) < 121:
            return f"Number of people aged {int(found[1])} to {int(found[2])}"
        found = re.fullmatch(r"(\d{1,2})_(\d{1,2})_((?:19|20)\d\d)", key)
        if found and self._day_first is not None:
            day, month = (int(found[i]) for i in ((1, 2) if self._day_first else (2, 1)))
            return f"Value on {day} {_MONTHS[month - 1]} {found[3]}" if 0 < month < 13 and 0 < day < 32 else ""
        if self._monthly and self._month(key):
            return f"Value for {self._month(key)}"
        if self._age_groups and self._ages_of(key):
            return "Number of people aged {} to {}".format(*self._ages_of(key))
        if self._ages and re.fullmatch(r"\d{1,3}", key) and int(key) < 121:
            return f"Number of people aged {int(key)}"
        found = re.fullmatch(r"((?:19|20)\d\d)(?:_(\d\d))?", key)
        if found and self._yearly and (not found[2] or (int(found[1]) + 1) % 100 == int(found[2])):
            return f"Value for {key.replace('_', '-')}"
        return ""

    @staticmethod
    def _official(key):
        """Recognize lad23nm and statefp20, whose standards put the year inside the name."""
        found = re.fullmatch(r"([a-z]+?)(\d\d)?(cd|nmw?)", key)
        if found and found[1] in _ONS:
            return f"{meanings._upper(_ONS[found[1]])} {_ONS_KINDS[found[3]]}{found[2] and ', ' + _full_year(found[2]) or ''}", _ONS_SOURCE
        found = re.fullmatch(r"([a-z]+?)([012]0)?", key)
        if found and found[1] in _TIGER:
            return f"{_TIGER[found[1]]}{found[2] and ', 20' + found[2] or ''}", _TIGER_SOURCE
        return "", ""

    def _long_form(self, token):
        """Return the one word of the title, or of another field, that a short form stands for."""
        if self._drains and token in _DRAINS:
            return _DRAINS[token]
        if not 3 <= len(token) <= 5:
            return ""
        # Pvmt drops its vowels, so a neighbour can settle it. Dept is only cut, which fits too many words.
        bare = not set("aeiou") & set(token[1:])
        pattern = re.compile(token[0] + "[aeiou]*" + ".*".join(token[1:]) + "e?s?")
        found = {_singular(word) for word in (self._words if bare and len(token) > 3 else self._title_words)
                 if len(token) > 3 and token not in _SEVERAL and len(word) > len(token) and word[0] == token[0]
                 and (word in _ORDINARY or word in PLAIN) and (word.startswith(token) or bare and pattern.fullmatch(word))}
        # The first letters of several words, as in SCC beside "Sacramento City College".
        for part in re.split(r"[^A-Za-z ]+", self.title.casefold()):
            words = part.split()
            for start in range(len(words)):
                for end in range(start + 2, min(len(words), start + 7) + 1):
                    run = words[start:end]
                    if run[0] not in _SMALL and run[-1] not in _SMALL and "".join(w[0] for w in run if w not in _SMALL) == token:
                        found.add(" ".join([*run[:-1], _singular(run[-1])]))
        return found.pop() if len(found) == 1 else ""

    def _gases(self, name, numeric):
        """Return the parts of a name that are pollutants."""
        pieces = _pieces(name.casefold())
        measured = numeric and self._air and all(piece in self._known_gases or piece in _MEASURING or piece.isdecimal() for piece in pieces)
        return {piece for piece in pieces if piece in self._known_gases and (measured or piece not in _UNSURE) and not (
            piece == "co" and {"county", "st", "state"} & self.names)}

    def _read(self, name, numeric=False):
        """Read every part of a name as words. Return an empty text when one part stays unknown."""
        if self.language or not name.isascii() or not re.search("[A-Za-z]{2}|[Oo]3", name):
            return ""
        folded = name.casefold()
        question = _YES_NO.fullmatch(folded)
        if question:
            read = self._read(question[1], numeric)
            return read and read + " (yes or no)"
        tokens, gases = [], self._gases(name, numeric)
        for piece in _pieces(name):
            # A032 is a code of the source, and O60 is over 60. F18 can be a year, so its digits stay apart.
            tokens += ["=" + piece.casefold()] if piece.casefold() in gases else (
                [piece.upper()] if re.fullmatch(r"[A-Za-z]{1,2}\d{3,}[A-Za-z]?|[Oo]\d\d", piece) else meanings._tokens(piece))
        tokens = _joined_years(tokens)
        for place in range(len(tokens) - 1, 0, -1):
            if tokens[place - 1] == "sub" and "sub" + tokens[place] in ("subarea", "subbasin", "subcategory", "subdivision", "sublayer", "subtype", "subzone"):
                tokens[place - 1:place + 1] = ["sub" + tokens[place]]
            elif tokens[place - 1] == "zip" and tokens[place] in ("code", "codes"):
                del tokens[place]
        if any(_YEAR.fullmatch(token) and re.fullmatch(r"\d\d", after) for token, after in zip(tokens[1:], tokens[2:])):
            # The two digits can be a month, an age or the start of a period.
            return ""
        last = tokens[-1]
        if any(re.fullmatch(r"\d{3,}", token) and not _YEAR.fullmatch(token) and tokens[max(0, i - 1):i] != ["per"]
               for i, token in enumerate(tokens)):
            return ""
        if tokens[0] == "of" or any(token.isdecimal() and after == "of" for token, after in zip(tokens, tokens[1:])):
            # The percent sign is lost in 20_of_homes.
            return ""
        if tokens[0].isdecimal() and not _YEAR.fullmatch(tokens[0]) or len(tokens) > 1 and len(last) == 1 and last.isalpha():
            return ""
        if len(name) == 10 and len(tokens) > 1 and last in _SHORT_TAILS and not (numeric and last in ("na", "nam")) and re.search(rf"[a-z]_?{last[0].upper()}{last[1:]}$|_{last}$", name if not name.isupper() else name.casefold()):
            tokens[-1] = last = _SHORT_TAILS[last]
        if len(tokens) > 1 and last == "m" and tokens[-2] in ("altitude", "depth", "distance", "elevation", "height", "length", "thickness", "width"):
            tokens[-1] = last = "meters"
        whole = _tail(last) if len(name) == 10 and len(tokens) > 1 and last.isalpha() and tokens[0] not in ("no", "nbr", "num") else ""
        if whole:
            tokens[-1] = last = whole
        elif len(name) == 10 and len(tokens) > 1 and (re.search(r"_\d$", name) or last.isalpha() and len(last) < 5 and not (
                last in PLAIN and (len(last) < 4 or last in _FREQUENT))):
            # A shapefile cuts a name after ten letters: Region_cod, TotalLandA, PrimaryCon.
            return ""
        if last == "ind" and len(tokens) > 1 and not numeric:
            # A number such as jobs_ind is about industry.
            tokens[-1] = "indicator"
        prose = len(tokens) > 7 or sum(token in _SMALL for token in tokens) > 1
        result = []
        for place, token in enumerate(tokens):
            words = self._part(tokens, place, prose)
            if not words:
                return ""
            # Many names hold a term and its short form: Children index (IDACI).
            if len(words[0].split()) < 3 or words[0] not in " ".join(result):
                result += words
        if not any(re.search("[a-z]{3}", word) and word not in _SMALL for word in result):
            return ""
        return " ".join(result).replace("- ", "-")

    @staticmethod
    def _strange(token):
        return token.isalpha() and not (_is_word(token) or token in _SMALL or token in _SPOKEN or token in _FORMS or token in SHORT)

    def _part(self, tokens, place, prose):
        """Return the words for one part of a name, or nothing when it is unknown."""
        token, last = tokens[place], place == len(tokens) - 1
        if token[0] == "=":
            return [_POLLUTANTS[token[1:]] if last else _POLLUTANTS[token[1:]].split(" (")[0]]
        if token.isupper() or re.match(r"\d", token):
            return [token]
        if token == "mw" and {"depth", "elev", "elevation", "level", "well", "wells"} & self._words:
            # Here it is a monitoring well.
            return []
        if token in _UNITS and place:
            return [f"({_UNITS[token]})" if last else _UNITS[token]]
        if token == "non" and not last:
            return [token + "-"]
        if token == "no":
            if last or tokens[place + 1] == "of":
                return ["number"]
            # No_lifts can be the number of lifts or a place without them.
            return ["no"] if prose and place else []
        if token == "a" and not prose:
            # In A4_level and in gov_a, it is a letter.
            return []
        if token in _SMALL or prose and token in _SPOKEN:
            return ["I" if token == "i" else token]
        long_form = self._long_form(token)
        if self._drains and token in _DRAINS:
            # Sl_no is a serial number, and gl_code belongs to a general ledger.
            return [] if token in ("gl", "sl") and {"account", "acct", "code", "id", "no", "num", "number"} & set(tokens) else [long_form]
        if token in _DAYS and len(set(tokens) & _DAYS.keys()) > 1:
            return [_DAYS[token]]
        if token == "inc" and place and tokens[place - 1] in _EARNERS:
            return ["income"]
        if token == "med" and tokens[place + 1:place + 2] and tokens[place + 1] in _EARNERS and {"inc", "income"} & set(tokens):
            return ["median"]
        if token == "inc" and place and not last and prose:
            return ["including"]
        if token in _UNCLEAR:
            return []
        if token in ("excl", "incl") and (not place or last):
            return []
        if token in _FORMS:
            return [_FORMS[token]]
        if token in SHORT and not prose:
            return [SHORT[token]]
        if _is_word(token):
            return [token]
        road = tokens[place + 1:place + 2] and tokens[place + 1] in _ROADS
        if road and len(token) > 4 and set("aeiou") & set(token):
            return [meanings._upper(token)]
        if long_form:
            return [long_form]
        if len(tokens) > 7 and len(token) > 3 and set("aeiou") & set(token) and sum(map(self._strange, tokens)) == 1:
            # One name of a place or a new word does not make a sentence unclear.
            return [token]
        parts = [] if road else _divide(token)
        if parts and parts[0] in ("no", "num"):
            parts = ["number", *([] if parts[1] == "of" else ["of"]), *parts[1:]]
        if parts and parts[-1] == "no":
            parts = [*parts[:-1], "number"]
        return [part if part in PLAIN or part in _ORDINARY else SHORT.get(part, part) for part in parts]

    def _refused(self, name, numeric):
        """Say whether the rules for one name know every part and still leave the meaning open."""
        tokens = meanings._tokens(name)
        if _joined_years(tokens) != tokens or tokens[:2] == ["no", "of"]:
            return False
        return 0 < len(tokens) < 8 and not tokens[0].isdecimal() and not self._gases(name, numeric) and (
            bool(meanings._expand(self._resolved(name, tokens))))

    def meaning(self, name, data_type):
        """Return (meaning, basis) or two empty strings."""
        key, numeric = name.casefold(), data_type in _NUMBERS
        text, basis = super().meaning(name, data_type)
        if arabic.is_arabic(name) or basis and basis not in ("name rule", meanings.READABLE):
            return text, basis
        if key == "long" and "lat" in self.names:
            return "Longitude of the location", COLUMNS
        paired = data_type == "String" and self._paired_language(name)
        if paired:
            return paired, COLUMNS
        found = re.fullmatch(r"pop(?:ulation)?_?(\d\d|(?:19|20)\d\d)?_?(?:per_?)?sq_?mi", key)
        if found:
            return f"Population per square mile{found[1] and ' in ' + _full_year(found[1]) or ''}", "name rule"
        series = self._series(key, numeric)
        if series:
            return series, COLUMNS
        official = self._official(key)
        if official[0] and not text:
            return official
        if _YES_NO.fullmatch(key) or self._gases(name, numeric):
            read = self._read(name, numeric)
            if read:
                return meanings._upper(read), "name rule"
        if self.title and numeric and not self._things and (
                key in ("measure", "obs", "obs_value", "observation") or key == "value" and data_type in ("Double", "Single")):
            # A whole number can be the code of a class, as in land cover.
            return f"Value of the measure in this table: {self.title}", TITLE
        if self.record and key in _GENERAL and basis in ("", meanings.READABLE):
            return f"{_GENERAL[key]} the {self.record}", TITLE
        if text or self._refused(name, numeric) or key.endswith("_fy"):
            return text, basis
        words = meanings._tokens(name)
        if len(words) > 1 and words[-1] in ("handle", "link", "page", "url") and _SITES.keys() & set(words):
            return f"Link to the {next(_SITES[word] for word in words if word in _SITES)} page", "name rule"
        read = self._read(name, numeric)
        if not read:
            return "", ""
        read = re.sub(r"\b(area|depth|distance|height|length|size|width) (feet|kilometers|meters|miles|square \w+|yards)$", r"\1 in \2", read)
        read = re.sub(r"^year (?=(?:completion|construction|demolition|installation|reconstruction|removal|replacement)$)", "year of ", read)
        return meanings._upper(read), meanings.READABLE if meanings.same_text(read, name) else "name rule"

    def spelled_out(self, name):
        """Return the name in full English words, to screen a short or foreign label for personal data."""
        return super().spelled_out(name) or self._read(name)

    def lists_people(self, name, alias=""):
        """Say whether the title makes one row a person and the field holds a name, a contact or a picture of that person."""
        if not self.people:
            return False
        for label in (name, alias or ""):
            for text in (label, self.spelled_out(label)):
                words = {word for word in meanings._tokens(text) if not word.isdecimal()}
                # The name of the street is no name of a person, but a photo or an address for mail nearly always is about one.
                if words & (_ABOUT_PEOPLE - {"name", "names"}) or words & _ABOUT_PEOPLE and all(word in _ABOUT_PEOPLE or word in _NAME_PARTS or _singular(word) in _PEOPLE for word in words):
                    return True
        return False


def from_values(meaning, values, web):
    """Return what the values say about the kind of field, or an empty text. No value enters the text."""
    if web:
        if (meaning or "").startswith("Link to "):
            return ""
        words = [word for word in (meaning or "").split() if word.casefold() not in _LINK_WORDS]
        rest = " ".join(word if word[1:] != word[1:].lower() else word.lower() if place == 0 else word for place, word in enumerate(words))
        rest = rest.removeprefix("to ").removesuffix(" to")
        rest = re.sub(r"^(?:(?:an?|for|of|the)(?:\s+|$))+|\s+(?:about|of)(?: the)?$", "", rest)
        return f"Web link: {rest}" if re.search("[A-Za-z]{2}", rest) else "Web link"
    said = {str(label).strip().casefold() for label, _ in values or ()}
    # N alone can mean north, and no alone is also the code of Norway.
    if said - {"no"} and (said <= {"yes", "no", "true", "false"} or said == {"y", "n"}) and meaning and "yes or no" not in meaning and not (
            meaning.casefold().startswith(("whether", "is ", "has "))):
        return f"{meaning} (yes or no)"
    return ""


_WHO = "(?:" + "|".join("""agent analyst applicant appraiser approver author beneficiary buyer caller citizen client collector complainant
    contact contractor councillor creator customer deceased doctor driller driver editor employee engineer farmer forester geologist
    grantee grantor guardian holder homeowner householder individual inspector investigator judge landlord
    landowner lessee lessor manager member nurse observer occupant officer owner patient permittee person
    physician pupil purchaser registrant reporter representative resident reviewer sampler seller signatory spouse
    staff student supervisor surveyor taxpayer teacher technician tenant user victim volunteer voter""".split()) + ")"
# A geologic member is a layer of rock, and a sampler can be a tool.
_WHO = _WHO.replace("|member|", r"|(?<!geologic )(?<!geological )(?<!stratigraphic )member(?! of the (?:\w+ )?(?:formation|group)\b)|").replace(
    "|sampler|", "|sampler(?! used)|")
_DETAIL = (r"(?:names?(?:\(s\))?|no\.|surnames?|initials?|signatures?|(?:tele)?phones?|mobiles?|fax|e-?mails?|address(?:es)?|logins?|ids?|identifiers?|"
           r"identification|numbers?|birthdays?|birth ?dates?)")
_SOME = r"(?:(?!(?:and|at|by|for|from|in|of|on|or|per|than|that|to|with)\b)[\w'\u2019-]+ ){0,3}"
# The person is the end of the phrase: the name of the user district is not about a user.
# At the start of a text, so that Date the inspector visited the site is a date and not an inspector.
_FIRST = (r"(?:(?:the|an?) )?(?:(?!(?:an?|and|at|by|date|day|depth|for|from|hours?|how|if|in|month|of|on|or|per|species|than|that|the|time|to|type|when|where|whether|with|"
          r"year)\b)[\w'\u2019-]+ ){0,3}")
_ENDS = (r"(?=$|\s*\d|\s*[^\w\s'\u2019-]|\s+(?:and|as|at|during|for|if|in|of|on|or|per|responsible|that|to|when|who|whose|with)\b|"
         r"\s+(?!building\b|housing\b|parking\b)\w+(?:ing|ed)\b)")
# Name of the owner is taken from the tax roll. Owner is exempt says nothing about a name.
_AFTER_DETAIL = _ENDS[:-1] + (r"|\s+[\u2013\u2014-]+\s|\s+(?:according|after|are|before|but|by|from|has|is|may|must|only|shown|since|taken|under|until|was|were|where|which|"
                             r"will|within)\b)")
# Definitions are sentences, so the rules for short labels do not fit them.
_PERSONAL_TEXT = re.compile("|".join((
    # Name of the inspector who signed, phone number of the owner, ID of each employee
    rf"\b{_DETAIL}(?:,? (?:and|or|&) [\w ]{{1,25}}?)? (?:of|for) {_SOME}{_WHO}s?{_AFTER_DETAIL}",
    r"\bnames? of (?:(?:the|each) )?(?:child|head of (?:the )?household|\w+(?: \w+){0,2} who)\b",
    # Owner name, surveyor's name, contact phone number
    rf"\b{_WHO}(?:['\u2019]s|s['\u2019]|s)? (?:(?:full|first|last|middle|legal|business|contact|home|work|mobile|cell|badge|licen[cs]e|account|mailing|street|"
    rf"postal|e-mail|person|person's) ){{0,3}}{_DETAIL}(?!\w)",
    # Observer who recorded the sighting
    rf"^{_FIRST}{_WHO}s?\b(?:,? \w+){{0,3}}? (?:who|whom|responsible|in charge|assigned|conducting|making|performing|filing)\b",
    r"^(?:the )?(?:who|whose|whom)\b",
    # Edited by, but not Collected by GPS or Reviewed by staff (Y/N)
    rf"^(?:last )?(?:assigned to|checked by|observed by|signed by|verified by|(?:approved|collected|created|edited|entered|inspected|issued|modified|recorded|reported|reviewed|updated) by)(?:\s*(?:$|[(:;,.])| {_SOME}(?!staff){_WHO}\b)",
    r"^(?:first|second|primary|site|emergency )*contact (?:details|info|information)\b|\bparents? names?\b|\bparent'?s'? names?\b",
    r"\b(?:first|last|middle|maiden|given|family)[ -](?:names?|initials?)\b",
    r"\b(?:date of birth|birth ?date|birthday|social security|ssn|dob|passport|iqama|national id(?:entity)?\b(?! of the (?:station|site|dataset))|driver'?s? licen[cs]e|"
    r"licen[cs]e plate|plate number|user ?name|login|password|bank account|iban|taxpayer id|tax id|e-?mail|mobile (?:phone|number)|cell(?:ular)? phone|surname)\b",
    r"\b(?:tele)?phones?\b(?! (?:booth|box|cable|company|duct|exchange|line|mast|network|pole|service|tower|utility))|\bfax\b",
    r"^(?:the )?(?:(?:full|complete|physical|street|site|situs|property|mailing|postal|home|residential|parcel|building|house|primary|location|civic|business) ){0,3}"
    r"address(?:es)?\b(?! (?:points?|ranges?|types?|numbers?|id|identifier|locator|status|units?|source|system|class|match)\b)",
)), re.I)
# Owner of the parcel is a person, unless the text goes on with kinds of organizations. Voters in the precinct are counted.
_ROLE_TEXT = re.compile(rf"^(?:{_FIRST}(?:owners|{_WHO}(?: person)?)|(?:the )?point of contact)(?:{_ENDS}|(?= from\b))(?!\s+(?:defined|occup\w+|owned|supplied)\b)", re.I)
# Owner of the road is no person, and neither is the owner in a text that lists city, county or state.
_ASSET = re.compile(r"^(?:the )?\w+ of (?:the |this |a )?(?:\w+ )?(?:airport|bridge|dam|line|main(?! \w)|network|pipe|pipeline|railroad|railway|road|route|street|system|track|utility)\b", re.I)
_BODIES = re.compile(r"\b(?:agency|authority|city|county|department|federal|jurisdiction|local|municipal|municipality|private|public|state)\b", re.I)
# This field contains the owner of the parcel. Enter the name of the inspector.
_LEAD = re.compile(
    r"^(?:please )?(?:(?:this|the) (?:field|attribute|column|value) )?(?:(?<=[den] )is|contains|describes|gives|holds|identifies|indicates|lists|records|represents|shows|specifies|stores|"
    r"enter|insert|add|see|same as|refer to)\b(?: the)?\s+", re.I)
_COUNTS = re.compile(r"^(?:the )?(?:(?:total|average|estimated|mean|median|maximum|minimum) )*(?:number|count|percent|percentage|proportion|rate|ratio|share|sum)s? of\b"
                     rf"(?! the (?:\w+ ){{0,2}}{_WHO}{_AFTER_DETAIL})(?!.*\b(?:account|badge|employee|identity|iqama|licen[cs]e|passport|phone|telephone)\b)", re.I)
# These tell the reader what to do. Contact Name in title case does not.
_REQUEST = re.compile(rf"^(?:(?i:please|for (?:more|further|questions|details|information)\b.*?) )?(?:(?i:contact|call|e-?mail|phone) (?i:the|your|us|our)\b"
                      rf"|(?i:contact|call) (?!(?i:{_DETAIL}|{_WHO}|info|information|details|first|last|full|title|cell|home|work|office|business|mailing|postal|street)\b)[A-Z]\w+)"
                      r"|^(?i:please (?:contact|call|e-?mail|phone|send|submit)|send|submit)\b")


def defines_person(text):
    """Say whether a definition in the source is about a person or a way to reach one."""
    for sentence in re.split(r"(?<=[\w)][.;!?])(?<!\b[Nn]o\.)\s+", text[:5000]):
        sentence = _LEAD.sub("", sentence)
        if _REQUEST.search(sentence) or _COUNTS.search(sentence):
            continue
        if _PERSONAL_TEXT.search(sentence) or _ROLE_TEXT.search(sentence) and not _ASSET.search(sentence) and (
                len({word.casefold() for word in _BODIES.findall(sentence)}) < 2 or re.search(r"\b(?:individual|person)\b", sentence, re.I)):
            return True
    return False


_FOREIGN_SMALL = frozenset("de del della der des di du el het la le les und von".split())


def reads_as_english(text):
    """Say whether most words of a text are known English words."""
    words = [word for word in re.findall(r"[^\W\d_]+", text.casefold()) if len(word) > 1]
    if _FOREIGN_SMALL.intersection(re.findall(r"[^\W\d_]+", text)):
        return False
    known = sum(word in _ORDINARY or word in PLAIN or word in RARE or word in _SPOKEN for word in words)
    return 2 * known > len(words)


# Alone or as the rest of a cut word, these explain nothing.
LEFTOVERS = frozenset("inter what which your".split())
_WELL_KNOWN = frozenset("gis id objectid osm utc uri url zip".split())
_NUMBERED = re.compile(r"(.*?[^\W\d])[\W_]*\d{1,2}")


def explains(text, names):
    """Say whether a label is plain English, so that it can stand as a meaning. Names holds the fields of the table."""
    text = re.sub(r"\bwithin \d+ ?(?:km|m|miles?)\b", "nearby", text, flags=re.I)
    # The unit has its own place.
    text = re.sub(r"(?<=\w) *[(\[] *[^\s()\[\]]{1,8} *[)\]]\s*$", "", text)
    words = [word.casefold() for word in re.findall(r"[^\W\d_]+", re.sub(r"(?<=[a-z])(?=[A-Z])", " ", text))]
    if len(words) > 3:
        # The owner of the data wrote a phrase.
        return reads_as_english(" ".join(words))
    if not words or words[-1] in _SMALL - {"by", "from", "to"} or words[-1] in ("are", "is", "non") or words == ["pin"] or LEFTOVERS & set(words) or not all(
            word in _WELL_KNOWN or word in _SMALL or len(word) > 1 and (_is_word(word) or _is_word(_singular(word))) for word in words):
        return False
    numbered = _NUMBERED.fullmatch(text.strip())
    if numbered:
        # County 1, County 2 and County 3 are a list. Incident 1 or Field 16 says too little.
        start = re.sub(r"[\W_]+", "", numbered[1]).casefold()
        return words != ["field"] and sum(bool(re.fullmatch(rf"{re.escape(start)}\d{{1,2}}", re.sub(r"[\W_]+", "", name).casefold())) for name in names) > 2
    return all(_YEAR.fullmatch(number) for number in re.findall(r"\d+", text))


_LINK_WORDS = frozenset("address href link page uri url web website".split())


def mentions_link(text):
    return bool(_LINK_WORDS & {word.casefold() for word in re.findall(r"[^\W_]+", text)})
