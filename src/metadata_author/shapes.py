# SPDX-License-Identifier: Apache-2.0
"""Compare fields with the shapes beside them, from plain coordinates and without ArcGIS."""
import math
import struct
from array import array
from decimal import Decimal

MAX_VERTICES = 1_000_000
# Reading shapes takes time. Wrong units, stale columns and misplaced features show in this many rows.
MAX_COMPARED = 20_000
# A whole shape and its geodesic size take much longer to read than the place of a point.
MAX_MEASURED = 2_000
_MAX_BANDS = 256
_MAX_DIGITS = 18
# How far a stored size may be from the drawn one.
TOLERANCE = 0.05


def rings(data):
    """Return the rings of a polygon in well-known binary as lists of points."""
    try:
        return _rings(memoryview(data), 0)[0]
    except (struct.error, IndexError, TypeError):
        raise ValueError("Not a readable polygon.") from None


def _rings(data, at):
    order = "<" if data[at] else ">"
    kind, count = struct.unpack_from(order + "2I", data, at + 1)
    at += 9
    # Heights and measures are marked by thousands (1003) or by the highest bits.
    size = 2 + (kind % 10000 // 1000 in (1, 3)) + (kind % 10000 // 1000 in (2, 3)) if kind < 0x10000000 else (
        2 + bool(kind & 0x80000000) + bool(kind & 0x40000000))
    kind = (kind & 0xFFFF) % 1000
    found = []
    if kind == 6:
        for _ in range(count):
            part, at = _rings(data, at)
            found += part
    elif kind == 3:
        for _ in range(count):
            points, = struct.unpack_from(order + "I", data, at)
            numbers = struct.unpack_from(f"{order}{points * size}d", data, at + 4)
            at += 4 + 8 * points * size
            found.append(list(zip(numbers[::size], numbers[1::size])))
    else:
        raise ValueError("Not a polygon.")
    return found, at


class _Region:
    """A polygon whose edges are sorted into horizontal bands, so that a point meets only a few of them."""

    def __init__(self, outline, near, geographic):
        self.near = near
        edges = [(*one, *other) for ring in outline for one, other in zip(ring, ring[1:]) if one != other]
        xs, ys = ([point[axis] for ring in outline for point in ring] for axis in (0, 1))
        self.left, self.right, self.bottom, self.top = min(xs), max(xs), min(ys), max(ys)
        # A degree of longitude is shorter away from the equator.
        self.narrow = max(0.01, math.cos(math.radians((self.bottom + self.top) / 2))) if geographic else 1
        self.bands = [[] for _ in range(max(1, min(_MAX_BANDS, len(edges) // 8)))]
        self.step = (self.top - self.bottom) / len(self.bands) or 1
        for edge in edges:
            for band in self._between(min(edge[1], edge[3]), max(edge[1], edge[3])):
                band.append(edge)

    def _between(self, low, high):
        last = len(self.bands) - 1
        first, end = (min(last, max(0, int((y - self.bottom) / self.step))) for y in (low, high))
        return self.bands[first:end + 1]

    def holds(self, x, y):
        """Say whether a point is inside, or so near the border that it can belong there."""
        near, narrow = self.near, self.narrow
        if not (self.left - near / narrow <= x <= self.right + near / narrow and self.bottom - near <= y <= self.top + near):
            return False
        inside = False
        for x1, y1, x2, y2 in self._between(y, y)[0]:
            if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
                inside = not inside
        return inside or any(_distance(x * narrow, y, x1 * narrow, y1, x2 * narrow, y2) <= near
                             for band in self._between(y - near, y + near) for x1, y1, x2, y2 in band)


def _distance(x, y, x1, y1, x2, y2):
    across, up = x2 - x1, y2 - y1
    # Two corners can be so close that nothing is left of the edge between them.
    square = across * across + up * up
    share = min(1, max(0, ((x - x1) * across + (y - y1) * up) / square)) if square else 0
    return math.hypot(x - x1 - share * across, y - y1 - share * up)


def _whole(text):
    text = text.strip()
    return int(text) if len(text) <= _MAX_DIGITS and text.isdecimal() else None


class Regions:
    """The polygons of one layer by the value of its key."""

    def __init__(self, near, geographic=False):
        self.near, self.geographic, self.vertices = near, geographic, 0
        self._known, self._numbers = {}, {}

    def add(self, key, outline):
        """Add a polygon. Return False when the layer is too large to compare."""
        self.vertices += sum(map(len, outline))
        if self.vertices > MAX_VERTICES:
            return False
        outline = [ring for ring in outline if len(ring) > 2]
        if key is not None and outline:
            region = self._known[key] = _Region(outline, self.near, self.geographic)
            number = _whole(key) if isinstance(key, str) else None
            if number is not None:
                # The texts 7 and 007 are two codes, so the number 7 means neither.
                self._numbers[number] = None if number in self._numbers else region
        return True

    def find(self, key):
        """Return the polygon that a value names. Text and numbers match when the text is a plain number."""
        if key in self._known:
            return self._known[key]
        return self._known.get(_whole(key)) if isinstance(key, str) else self._numbers.get(key)


class Places:
    """Count the features that lie outside the polygon that their own field names."""

    def __init__(self, regions):
        self.regions = regions
        self.checked = self.outside = self.unmatched = 0

    def add(self, key, x, y):
        if key is None or isinstance(key, str) and not key.strip():
            return
        region = self.regions.find(key)
        if region is None:
            self.unmatched += 1
        else:
            self.checked += 1
            self.outside += not region.holds(x, y)


def _decimals(value):
    # Fifteen digits hide the noise of 3.6550000000000002.
    return max(0, -Decimal(format(value, ".15g")).normalize().as_tuple().exponent)


class Sizes:
    """Compare a stored area or length with the drawn one, both in the unit of the field."""

    def __init__(self):
        self._stored, self._drawn = array("d"), array("d")

    def add(self, stored, drawn):
        self._stored.append(stored)
        self._drawn.append(drawn)

    def result(self):
        """Count the sizes that differ, and give the extremes of those on both sides."""
        # A column of whole numbers was rounded, but one precise number shows that the others were not.
        rounding = 0.5 * 10.0 ** -max(map(_decimals, self._stored), default=0) if any(self._stored) else 0
        pairs = [(stored, drawn) for stored, drawn in zip(self._stored, self._drawn)
                 if abs(stored - drawn) > max(TOLERANCE * drawn, rounding)]
        ends = [[min(side), max(side)] for side in zip(*pairs)] or [None, None]
        return {"checked": len(self._stored), "different": len(pairs), "stored": ends[0], "drawn": ends[1]}
