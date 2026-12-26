# SPDX-License-Identifier: Apache-2.0
"""Fields are compared with shapes from plain coordinates, so no ArcGIS installation is needed."""
import math
import random
import struct
import sys
from contextlib import nullcontext
from types import SimpleNamespace as Obj

import pytest

from metadata_author import fieldrules, mdgen, readers, shapes

SQUARE = [(0.0, 0.0), (0.0, 10.0), (10.0, 10.0), (10.0, 0.0), (0.0, 0.0)]
HOLE = [(4.0, 4.0), (6.0, 4.0), (6.0, 6.0), (4.0, 6.0), (4.0, 4.0)]


def binary(parts, extra=0, kind=0):
    def polygon(outline):
        body = b"".join(struct.pack("<I", len(ring)) + b"".join(
            struct.pack(f"<{2 + extra}d", *point, *[7.0] * extra) for point in ring) for ring in outline)
        return struct.pack("<BII", 1, 3 + kind, len(outline)) + body
    if len(parts) == 1:
        return polygon(parts[0])
    return struct.pack("<BII", 1, 6 + kind, len(parts)) + b"".join(map(polygon, parts))


@pytest.mark.parametrize("extra,kind", [(0, 0), (1, 1000), (1, 2000), (2, 3000), (1, 0x80000000), (2, 0xC0000000)])
def test_polygons_are_read_with_or_without_heights(extra, kind):
    assert shapes.rings(binary([[SQUARE, HOLE]], extra, kind)) == [SQUARE, HOLE]
    assert shapes.rings(bytearray(binary([[SQUARE], [HOLE]], extra, kind))) == [SQUARE, HOLE]


@pytest.mark.parametrize("data", [struct.pack("<BII", 1, 2, 0), b"", b"\x01", binary([[SQUARE]])[:40], None])
def test_a_line_or_damaged_data_is_not_a_polygon(data):
    with pytest.raises(ValueError):
        shapes.rings(data)


@pytest.mark.parametrize("x,y,inside", [(1, 1, True), (5, 5, False), (11, 5, False), (10.05, 5, True), (10.2, 5, False),
                                        (0, 0, True), (4.05, 5, True), (5, -0.05, True), (5, 10.05, True)])
def test_holes_and_borders(x, y, inside):
    regions = shapes.Regions(0.1)
    assert regions.add("A", [SQUARE, HOLE])
    assert regions.find("A").holds(x, y) is inside


def test_bands_agree_with_a_plain_check_of_every_edge():
    rng = random.Random(4)
    ring = [((5 + 4 * rng.random()) * math.cos(a / 200 * math.pi), (5 + 4 * rng.random()) * math.sin(a / 200 * math.pi))
            for a in range(400)]
    ring.append(ring[0])
    regions = shapes.Regions(0)
    regions.add(1, [ring])
    for _ in range(2000):
        x, y = rng.uniform(-9, 9), rng.uniform(-9, 9)
        plain = sum((a[1] > y) != (b[1] > y) and x < (b[0] - a[0]) * (y - a[1]) / (b[1] - a[1]) + a[0]
                    for a, b in zip(ring, ring[1:])) % 2 == 1
        assert regions.find(1).holds(x, y) is plain


def test_text_and_numbers_name_the_same_polygon_only_when_it_is_clear():
    regions = shapes.Regions(0)
    for key in ("7", "08", "8", "N"):
        regions.add(key, [SQUARE])
    assert regions.find(7) and regions.find(7.0) and regions.find("N")
    assert not regions.find(8) and not regions.find("07") and not regions.find("x")
    regions = shapes.Regions(0)
    regions.add(7, [SQUARE])
    assert regions.find("7") and not regions.find("7a")


def test_a_layer_with_too_many_corners_is_left_out(monkeypatch):
    monkeypatch.setattr(shapes, "MAX_VERTICES", 6)
    regions = shapes.Regions(0)
    assert regions.add(1, [SQUARE]) and not regions.add(2, [SQUARE])


@pytest.mark.parametrize("pairs,different", [
    ([(3.79, 3.7857)], 0), ([(3.25, 3.7857)], 1), ([(12.0, 14.0)], 1), ([(0.12, 0.1249)], 0),
    ([(4.0, 4.3), (0.0, 0.3)], 0),  # rounded to whole numbers
    ([(4.0, 4.3), (2.25, 2.25)], 1),  # the column is precise, so 4 is not 4.3
    ([(0.0, 0.0004), (0.0, 0.3)], 2),  # never calculated
    ([(1e-7, 0.4), (2e-7, 0.3)], 2),  # the wrong unit
])
def test_a_rounded_size_still_matches(pairs, different):
    sizes = shapes.Sizes()
    for pair in pairs:
        sizes.add(*pair)
    result = sizes.result()
    assert (result["checked"], result["different"]) == (len(pairs), different)
    assert (result["stored"] is None) == (different == 0)


@pytest.mark.parametrize("name,unit,geometry,size", [
    ("area_km2", "km²", "polygons", 1e6), ("ACRES", "acres", "polygons (Z)", 4046.8564224), ("area_in_meters", "m²", "polygons", 1),
    ("gis_length_ft", "ft", "lines", 0.3048), ("floor_area_m2", "m²", "polygons", 0), ("bridge_length_m", "m", "lines", 0),
    ("area_km2", "km²", "points", 0), ("area_km2", "", "polygons", 0), ("area", "km²", "polygons", 1e6)])
def test_only_a_field_about_the_whole_shape_is_compared(name, unit, geometry, size):
    assert fieldrules.size_of_shape([name], unit, geometry) == size


@pytest.mark.parametrize("alias,meaning,compared", [
    ("Floor area (m\u00b2)", "", False), ("", "Area of the roof", False), ("Parcel area", "Area of the feature", True),
    ("AREA", "", True), ("District area", "", False)])
def test_every_label_must_be_about_the_whole_shape(alias, meaning, compared):
    assert bool(fieldrules.size_of_shape(["AREA", alias, meaning], "m\u00b2", "polygons", "Land\\Parcels")) is compared


class Polygon:
    pointCount = 5

    def __init__(self, x, area=1e6):
        ring = [(x + a / 10, b / 10) for a, b in SQUARE]
        self.WKB, self.labelPoint, self.area = bytearray(binary([[ring]])), Obj(X=x + 0.5, Y=0.5), area

    def getArea(self, method, unit):
        assert (method, unit) == ("GEODESIC", "SQUAREMETERS")
        return self.area


def city(monkeypatch, kind="Point", datum="WGS"):
    """Zones 1 to 3 beside each other. Every post is in its zone except the last."""
    zones = [("Z1", 1.0, Polygon(0)), ("Z2", 1.0, Polygon(1)), ("Z3", 9.0, Polygon(2))]
    places = [(0.5, 0.5), (1.5, 0.5), (2.5, 0.5), (0.5, 0.5), (None, None)]
    if kind == "Polygon":
        places = [Polygon(0), Polygon(1), Polygon(2), Polygon(0), None]
    posts = list(zip(("Z1", "Z2", "Z3", "Z3", "Z1"), places))
    items = [Obj(longName="Posts", isFeatureLayer=True, rows=posts, names=["zone_id"], shape=kind, datum=datum),
             Obj(longName="Zones", isFeatureLayer=True, rows=zones, names=["zone_id", "area_km2"], shape="Polygon", datum="WGS")]

    def cursor(item, columns, **options):
        assert "spatial_reference" in options or item.names[0] == columns[0] or columns == ["area_km2", "SHAPE@"]
        place = [item.names.index(name) if name in item.names else -1 for name in columns]
        return nullcontext(iter([tuple(row[at] for at in place) for row in item.rows]))

    monkeypatch.setitem(sys.modules, "arcpy", Obj(
        Describe=lambda item: Obj(shapeType=item.shape, spatialReference=Obj(
            name=item.datum, type="Geographic", metersPerUnit=0, GCS=Obj(name=item.datum))),
        da=Obj(SearchCursor=cursor)))
    kinds = {"zone_id": "String", "area_km2": "Double"}
    layers = [{"name": item.longName, "geometry": "points" if item.shape == "Point" else "polygons", "notes": [], "joined": False,
               "count": len(item.rows), "fields": mdgen.profile([(n, n, kinds[n], {}) for n in item.names],
                                                               [row[:-1] for row in item.rows])} for item in items]
    mdgen.suggest_fields(layers)
    return items, layers


@pytest.mark.parametrize("kind", ["Point", "Polygon"])
def test_features_are_compared_with_the_polygon_they_name(monkeypatch, kind):
    items, layers = city(monkeypatch, kind)
    readers.compare_shapes(items, layers, {})
    posts, zones = layers
    assert posts["places"] == [{"field": "zone_id", "to": "Zones", "checked": 4, "outside": 1,
                                "unmatched": 0, "middle": kind == "Polygon"}]
    assert zones["sizes"] == [{"field": "area_km2", "checked": 3, "different": 1, "stored": [9.0, 9.0], "drawn": [1.0, 1.0]}]
    assert not zones["places"] and not posts["notes"] + zones["notes"]


def test_a_large_layer_of_polygons_is_not_loaded(monkeypatch):
    items, layers = city(monkeypatch)
    monkeypatch.setattr(shapes, "MAX_MEASURED", 2)
    monkeypatch.setattr(readers, "_regions", lambda *args: pytest.fail("loaded"))
    readers.compare_shapes(items, layers, {})
    assert not layers[0]["places"] and layers[0]["notes"] == [mdgen.SHAPES_NOT_COMPARED]


def test_layers_on_two_datums_are_not_compared(monkeypatch):
    items, layers = city(monkeypatch, datum="Ain el Abd")
    readers.compare_shapes(items, layers, {})
    assert layers[0]["places"] == [] and layers[0]["notes"] == [mdgen.SHAPES_NOT_COMPARED]
    assert mdgen.SHAPES_NOT_COMPARED in mdgen.NOTES


def test_a_road_can_cross_districts(monkeypatch):
    items, layers = city(monkeypatch)
    items[0].shape, layers[0]["geometry"] = "Polyline", "lines"
    readers.compare_shapes(items, layers, {})
    assert layers[0]["places"] == [] and not layers[0]["notes"]


@pytest.mark.parametrize("name,layer,size", [
    ("depth_m", "Depth contours", 0), ("width_m", "River width", 0), ("road_km", "Roads", 0), ("river_length_km", "Rivers", 0), ("total_length_km", "Rivers", 0), ("shape_length_km", "Roads", 1000)])
def test_another_quantity_of_a_line_is_not_its_length(name, layer, size):
    assert fieldrules.size_of_shape([name], name.rpartition("_")[2], "lines", layer) == size


@pytest.mark.parametrize("name,layer,compared", [
    ("building_area_m2", "Building parcels", False), ("building_area_m2", "Buildings", False), ("F_AREA_M2", "Parcels", False), ("parcel_area_m2", "Land\\Parcels 2024", True),
    ("district_area_m2", "Buildings by district", False), ("parcel_area_m2", "Parcels by district", True),
    ("AREA_M", "Parcels", True)])
def test_a_part_of_a_polygon_is_not_its_area(name, layer, compared):
    assert bool(fieldrules.size_of_shape([name], "m\u00b2", "polygons", layer)) is compared


def test_only_the_first_rows_of_a_large_layer_are_measured(monkeypatch):
    items, layers = city(monkeypatch)
    monkeypatch.setattr(shapes, "MAX_COMPARED", 1)
    monkeypatch.setattr(shapes, "MAX_MEASURED", 1)
    readers.compare_shapes(items, layers, {})
    assert [size["checked"] for layer in layers for size in layer["sizes"]] == [1]
    assert {place["checked"] + place["unmatched"] for layer in layers for place in layer["places"]} <= {1}


def test_a_link_to_a_place_elsewhere_is_no_mistake(monkeypatch):
    items, layers = city(monkeypatch)
    monkeypatch.setattr(readers, "_compare_place", lambda *args: {"checked": 5, "outside": 3})
    readers.compare_shapes(items, layers, {})
    assert not any(layer["places"] for layer in layers)


@pytest.mark.parametrize("fault", [RuntimeError, TypeError, ZeroDivisionError, readers.SelectionError])
def test_a_failed_comparison_does_not_stop_the_run(monkeypatch, fault):
    items, layers = city(monkeypatch)

    def broken(*args, **options):
        raise fault("private diagnostic")

    sys.modules["arcpy"].da.SearchCursor = broken
    readers.compare_shapes(items, layers, {})
    assert "private diagnostic" not in repr(layers) and layers[1]["notes"] == [mdgen.SHAPES_NOT_COMPARED]


def test_the_comparison_can_be_cancelled(monkeypatch):
    items, layers = city(monkeypatch)
    with pytest.raises(readers.Cancelled):
        readers.compare_shapes(items, layers, {}, lambda: True)


def test_a_joined_area_can_describe_another_table(monkeypatch):
    items, layers = city(monkeypatch)
    layers[1]["joined"] = True
    readers.compare_shapes(items, layers, {})
    assert layers[1]["sizes"] == [] and layers[0]["places"]


def test_single_precision_is_no_proof_of_a_precise_area(monkeypatch):
    items, layers = city(monkeypatch)
    single = struct.unpack("f", struct.pack("f", 123.45))[0]
    items[1].rows = [("Z1", single, Polygon(0, 123.452e6)), ("Z2", 0.02, Polygon(1, 0.0244e6)), ("Z3", 0.5, Polygon(2, 0.5e6))]
    layers[1]["fields"][1]["type"] = "Single"
    readers.compare_shapes(items, layers, {})
    assert layers[1]["sizes"][0]["different"] == 0


def test_a_value_without_a_polygon_is_counted():
    regions = shapes.Regions(0)
    regions.add("A", [SQUARE])
    places = shapes.Places(regions)
    for key in ("A", "B", None, " "):
        places.add(key, 1, 1)
    assert (places.checked, places.outside, places.unmatched) == (1, 0, 1)


def test_a_marker_names_no_polygon(monkeypatch):
    items, layers = city(monkeypatch)
    items[0].rows.append(("N/A", (0.5, 0.5)))
    layers[0]["fields"][0]["missing"] = [{"value": "N/A", "count": 1}]
    readers.compare_shapes(items, layers, {})
    assert layers[0]["places"][0]["unmatched"] == 0


@pytest.mark.parametrize("different,shown", [(1, True), (2, False)])
def test_a_field_that_seldom_fits_describes_something_else(monkeypatch, different, shown):
    items, layers = city(monkeypatch)
    monkeypatch.setattr(shapes.Sizes, "result", lambda self: {"checked": 3, "different": different, "stored": [1, 2], "drawn": [3, 4]})
    readers.compare_shapes(items, layers, {})
    assert any(layer["sizes"] for layer in layers) is shown


@pytest.mark.parametrize("labels,unit,geometry,size", [
    (["area_sqft", "", "Area square feet"], "ft\u00b2", "polygons", 0.09290304), (["areasqkm"], "km\u00b2", "polygons", 1_000_000),
    (["lengthkm"], "km", "lines", 1000), (["floorareasqkm"], "km\u00b2", "polygons", 0)])
def test_joined_and_spelled_units_do_not_hide_a_size(labels, unit, geometry, size):
    assert fieldrules.size_of_shape(labels, unit, geometry) == size


def test_the_border_is_as_wide_to_the_east_as_to_the_north():
    metre = 1 / 111_320
    regions = shapes.Regions(metre, True)
    regions.add(1, [[(10, 60), (10, 61), (11, 61), (11, 60), (10, 60)]])
    place = regions.find(1)
    assert place.holds(11 + 1.6 * metre, 60.5) and not place.holds(11 + 3 * metre, 60.5)
    assert place.holds(10.5, 61 + 0.9 * metre) and not place.holds(10.5, 61 + 1.6 * metre)


def test_two_corners_at_the_same_place_do_not_stop_the_run():
    step = 10.000000000000002
    regions = shapes.Regions(1e-5, True)
    regions.add(1, [[(10, 60), (step, 60), (11, 60), (11, 61), (10.5, 60.2), (10, 61), (10, 60)]])
    assert not regions.find(1).holds(10.5, 60.9) and shapes._distance(3, 4, 0, 0, 0, 0) == 5
