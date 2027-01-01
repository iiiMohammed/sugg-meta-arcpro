# SPDX-License-Identifier: Apache-2.0
"""Tests for reading the map in a process without an ArcGIS installation."""
import sys
import types
from contextlib import nullcontext
from types import SimpleNamespace as Obj

import pytest

from metadata_author import readers


def _lyr(name, **properties):
    return Obj(name=name, longName=name, isFeatureLayer=properties.pop("isFeatureLayer", True), isBasemapLayer=False, **properties)


@pytest.fixture
def inventory(monkeypatch):
    public = _lyr("Plots")
    hidden = _lyr("Terrain")
    hidden.isBasemapLayer = True
    data = Obj(listTables=lambda: [Obj(longName="Year")],
               listLayers=lambda: [hidden, _lyr("Terrain\\Cover"), public, _lyr("Park\\Plots")])
    api = Obj(Describe=lambda _: Obj(fields=[], shapeType="Point"),
              da=Obj(SearchCursor=lambda item, cols: nullcontext(iter([((1, 2),), ((4, 3),)]))))
    monkeypatch.setitem(sys.modules, "arcpy", api)
    return data, api


def test_group_paths_and_standalone_tables(inventory):
    data, _ = inventory
    records = readers.profile_layers(data, stats=False)
    assert [(x["name"], x["geometry"]) for x in records] == [
        ("Plots", "points"), ("Park\\Plots", "points"), ("Year", "table")]
    assert all(x["count"] == 2 for x in records)


def test_layers_that_cannot_be_described(inventory):
    data, _ = inventory
    other = {"isFeatureLayer": False}
    before = data.listLayers()
    data.listLayers = lambda: [
        *before[:2], _lyr("Terrain\\Hillshade", isRasterLayer=True, **other), *before[2:],
        _lyr("Photos", isGroupLayer=True, **other), _lyr("Photos\\2025", isRasterLayer=True, **other),
        _lyr("Photos\\2025\\Band 1", isRasterLayer=True, **other),
        _lyr("Mosaic", isRasterLayer=True, **other), _lyr("Mosaic\\Footprint"), _lyr("Mosaic\\Image", isRasterLayer=True, **other),
        _lyr("Buildings 3D", **other), _lyr("Buildings 3D\\Walls", **other), _lyr("Photos 2025", **other),
        _lyr("Road names"), _lyr("Road names\\Class 1", **other),
        _lyr("Parks", **other), _lyr("Parks", isGroupLayer=True, **other), _lyr("Parks\\Trees")]
    assert readers.left_out(data) == (["Photos\\2025", "Mosaic\\Image"], ["Buildings 3D", "Photos 2025", "Parks"])
    assert [item.longName for item in readers.map_sources(data)] == ["Plots", "Park\\Plots", "Mosaic\\Footprint",
                                                                   "Road names", "Parks\\Trees", "Year"]


@pytest.mark.parametrize("fault", [OSError, RuntimeError, TypeError])
def test_reading_errors(inventory, fault):
    data, api = inventory

    def error(*args):
        raise fault("ERROR 000229: not for display")

    if fault is OSError:
        api.Describe = error
    else:
        api.da.SearchCursor = error
    if fault is TypeError:
        with pytest.raises(TypeError):
            readers.profile_layers(data)
    else:
        with pytest.raises(readers.LayerUnreadable) as problem:
            readers.profile_layers(data)
        assert "000229" in str(problem.value) and "Plots" in str(problem.value)
        assert "not for display" not in str(problem.value)


def test_cancel_at_first_progress_message(inventory):
    seen = []
    with pytest.raises(readers.Cancelled):
        readers.profile_layers(inventory[0], lambda *pair: seen.append(pair), lambda: bool(seen))
    assert seen == [("Plots", 0)]


def test_codes_are_scoped_to_workspace_and_subtype(inventory):
    _, api = inventory
    responses = []
    domain = Obj(name="Condition", domainType="CodedValue", codedValues={1: "Fair"})

    def query(owner):
        responses.append(owner)
        return [domain]

    api.da.ListDomains = query
    root = "mapping.gdb"
    desc = Obj(path=root + "/Land", catalogPath=root + "/Land/Plots")
    domains = readers._domains(desc)
    assert responses == [root] and domains["Condition"].codedValues == {1: "Fair"}
    api.da.ListSubtypes = lambda _: {
        9: {"Name": "Plot", "SubtypeField": "use", "FieldValues": {"grade": (1, domain)}},
        4: {"Name": "Lake", "SubtypeField": "use", "FieldValues": {"grade": (1, Obj(codedValues={1: "Low"}))}},
    }
    codes, subtypes, unread = readers._subtypes(desc, domains)
    assert [item["code"] for item in subtypes["items"]] == [4, 9] and not unread
    assert codes["grade"][1] == "Fair / Low" and codes["use"][4] == "Lake"


def test_structural_columns_do_not_enter_cursor(inventory):
    _, api = inventory
    fields = [Obj(name="joined." + key, aliasName=key, type=dtype) for key, dtype in [
        ("GlobalID", "GUID"), ("file", "Blob"), ("SHAPE_AREA", "Double"), ("value", "Double")]]
    api.Describe = lambda _: Obj(fields=fields)
    assert [f[0] for f in readers.layer_fields(None)] == ["joined.value"]


def _document(*entries):
    return "<metadata><eainfo><detailed>" + "".join(
        f"<attr><attrlabl>{name}</attrlabl><attrdef>{text}</attrdef></attr>" for name, text in entries) + "</detailed></eainfo></metadata>"


def _described(monkeypatch, xml, path="C:/data/plots.shp"):
    def metadata(target):
        assert target == path
        if isinstance(xml, Exception):
            raise xml
        return Obj(xml=xml)

    monkeypatch.setitem(sys.modules, "arcpy", Obj(Describe=lambda _: Obj(catalogPath=path), metadata=Obj(Metadata=metadata)))
    return readers.definitions(None)


def test_the_source_defines_its_fields(monkeypatch):
    xml = _document(("ZONE", " Flood zone "), ("empty", ""), ("a", "Automatic"), ("b", "Automatic"), ("c", "Automatic"),
                    ("twice", "First"), ("Twice", "Second"))
    assert _described(monkeypatch, xml) == {
        f"{table}{name}": texts for table in ("", "plots.") for name, texts in {
            "zone": ("Flood zone", "Flood zone"), "a": ("", "Automatic"), "b": ("", "Automatic"), "c": ("", "Automatic"),
            "twice": ("", "First. Second")}.items()}


@pytest.mark.parametrize("xml", ["", None, "<metadata>", "no xml", RuntimeError("no metadata"), OSError(), AttributeError(),
                                 '<!DOCTYPE m [<!ENTITY a "b">]>' + _document(("zone", "&a;"))])
def test_a_source_without_readable_metadata_defines_nothing(monkeypatch, xml):
    assert _described(monkeypatch, xml) == {}


def test_markup_in_a_definition_and_an_encoding_do_no_harm(monkeypatch):
    xml = '<?xml version="1.0" encoding="UTF-16"?>' + _document(("k7", "Name <b>of the</b> owner\u00e9"))
    assert _described(monkeypatch, xml, "C:/data/PLOTS.SHP")["plots.k7"][0] == "Name of the owner\u00e9"


def test_the_metadata_of_a_service_is_not_requested(monkeypatch):
    assert _described(monkeypatch, AssertionError("asked"), "https://example.org/FeatureServer/0") == {}


def test_map_enumeration_preserves_zero_match_table_selection(monkeypatch):
    import contextlib

    from metadata_author.readers import map_sources, preserve_table_selections

    state = types.SimpleNamespace(selection=set())
    table = _lyr("Sites", isFeatureLayer=False, getSelectionSet=lambda: state.selection)

    def list_layers():
        state.selection = None
        return []

    def restore(source, mode, query):
        assert source is table and mode == "NEW_SELECTION" and query == "1=0"
        state.selection = set()

    fake = types.SimpleNamespace(LogMetadata=contextlib.nullcontext, LogHistory=contextlib.nullcontext,
                                 management=types.SimpleNamespace(SelectLayerByAttribute=restore))
    monkeypatch.setitem(sys.modules, "arcpy", fake)
    m = types.SimpleNamespace(listTables=lambda: [table], listLayers=list_layers)
    with preserve_table_selections(m):
        assert map_sources(m) == [table]
    assert state.selection == set()


@pytest.mark.parametrize("value", [float("inf"), float("-inf"), "NaN", "Infinity", 10**400])
def test_invalid_optional_statistic_is_ignored(value):
    from metadata_author.readers import _number
    assert _number(value) is None
    assert _number("0.5") == 0.5


@pytest.mark.parametrize("selected", [set(), {2}, {1, 3}])
def test_disposal_does_not_clear_a_live_table_between_calls(monkeypatch, selected):
    import contextlib
    import gc
    import weakref

    from metadata_author.readers import _selected_tables, preserve_table_selections

    class Proxy:
        def getSelectionSet(self):
            return state.selection

        def setSelectionSet(self, ids, method):
            assert method == "NEW"
            state.selection = set(ids)

        def __del__(self):
            state.selection = None

    def restore(source, mode, query):
        assert mode == "NEW_SELECTION" and query == "1=0"
        state.selection = set()

    state = types.SimpleNamespace(selection=selected)
    fake = types.SimpleNamespace(LogMetadata=contextlib.nullcontext, LogHistory=contextlib.nullcontext,
                                 management=types.SimpleNamespace(SelectLayerByAttribute=restore))
    monkeypatch.setitem(sys.modules, "arcpy", fake)
    m = types.SimpleNamespace(URI="MapTest", listTables=lambda: [Proxy()])
    other = types.SimpleNamespace(URI="Different", listTables=list)
    previous = None
    for _ in range(3):
        with preserve_table_selections(m) as tables:
            ref = weakref.ref(tables[0])
        del tables
        with preserve_table_selections(other):
            pass
        gc.collect()
        assert previous is None or previous() is None
        assert len(_selected_tables[m.URI]) == 1
        assert state.selection == selected
        previous = ref
    state.selection = None
    with preserve_table_selections(m):
        pass
    gc.collect()
    assert previous() is None and m.URI not in _selected_tables


@pytest.mark.parametrize("spatial", [True, False])
def test_saved_selection_is_cleared_only_on_a_disposable_view(monkeypatch, spatial):
    import contextlib

    from metadata_author.readers import _read_view

    source = _lyr("Sample", getDefinition=lambda _: types.SimpleNamespace(selectionSetURI="saved"))
    view = object()
    calls = []

    def make(layer, name):
        assert layer is source and name.startswith("smread")
        return types.SimpleNamespace(getOutput=lambda _: view)

    methods = types.SimpleNamespace(SelectLayerByAttribute=lambda ref, mode: calls.append((ref, mode)),
                                    Delete=lambda ref: calls.append((ref, "removed")))
    setattr(methods, "MakeFeatureLayer" if spatial else "MakeTableView", make)
    monkeypatch.setitem(sys.modules, "arcpy", types.SimpleNamespace(
        EnvManager=lambda **kw: contextlib.nullcontext(), management=methods))
    with pytest.raises(RuntimeError), _read_view(source, spatial) as actual:
        assert actual is view
        raise RuntimeError("cancelled")
    assert calls == [(view, "CLEAR_SELECTION"), (view, "removed")]


def test_coordinate_validation_and_filtered_bounds(inventory):
    data, api = inventory
    item = data.listLayers()[1]
    item.definitionQuery = "grade > 0"
    data.listLayers = lambda: [item]
    data.listTables = list
    sr = Obj(name="WGS 84", factoryCode=4326)
    api.Describe = lambda _: Obj(fields=[], shapeType="Point", spatialReference=sr)
    coordinates = [(2, 8), None, (7, 3), (None, 1), (1, None), (float("nan"), 1),
                   (2, float("nan")), (float("inf"), 5), (9, -float("inf"))]
    api.da.SearchCursor = lambda *_: nullcontext(((xy,) for xy in coordinates))
    result, = readers.profile_layers(data, stats=False)
    assert result["count"] == 9 and result["empty_shapes"] == 7
    assert result["extent_wgs84"] == [2, 3, 7, 8]
    assert result["fields"] == []


def test_cancel_after_ten_thousand_observations(inventory):
    data, api = inventory
    positions = []

    def limited():
        for _ in range(10_000):
            yield ((0, 1),)
        pytest.fail("Read past the cancellation boundary")

    api.da.SearchCursor = lambda *_: nullcontext(limited())
    with pytest.raises(readers.Cancelled):
        readers.profile_layers(data, progress=lambda _, position: positions.append(position),
                               cancelled=lambda: 10_000 in positions, stats=False)
    assert positions == [0, 10_000]


def test_domains_and_subtypes_reach_the_profile(inventory):
    data, api = inventory
    material = Obj(name="Material", domainType="CodedValue", codedValues={1: "PVC"}, range=None)
    small = Obj(name="Small", domainType="Range", codedValues=None, range=(0, 50))
    large = Obj(name="Large", domainType="Range", codedValues=None, range=(51, 900))
    fields = [Obj(name=n, aliasName=n, type="SmallInteger", domain=d)
              for n, d in (("kind", ""), ("material", "Material"), ("size", "Small"), ("other", "Absent"))]
    api.Describe = lambda _: Obj(fields=fields, path="water.gdb", catalogPath="water.gdb/Pipes")
    api.da.ListDomains = lambda _: [material, small, large]
    api.da.ListSubtypes = lambda _: {
        2: {"Name": "Main", "SubtypeField": "kind", "FieldValues": {"material": (1, material), "size": (60, large)}},
        1: {"Name": "Lateral", "SubtypeField": "kind", "FieldValues": {"material": (1, material), "size": (9, small)}},
    }
    api.da.SearchCursor = lambda *_: nullcontext(iter([(1, 1, 20, 3), (2, 1, 60, 3)]))
    data.listLayers = list
    record, = readers.profile_layers(data, stats=False)
    kind, pipe, size, other = record["fields"]
    assert {"code": 1, "label": "Lateral", "count": 1} in kind["codes"] and len(kind["codes"]) == 2
    assert pipe["domain"] == {"name": "Material", "kind": "coded"} and pipe["codes"][0]["count"] == 2
    assert size["domain"] == {"varies_by_subtype": True} and "domain" not in other
    assert record["subtypes"]["items"][1] == {"code": 2, "name": "Main", "fields": [
        {"field": "size", "domain": {"name": "Large", "kind": "range", "range": [51, 900]}}]}
    assert record["notes"] == [readers.mdgen.DOMAINS_UNREAD]


def test_dataset_without_subtypes_keeps_its_field_domains(inventory):
    _, api = inventory
    domain = Obj(name="Use", domainType="CodedValue", codedValues={"R": "Retail"})
    description = Obj(path="city.gdb", catalogPath="city.gdb/Lots",
                      fields=[Obj(name="use", aliasName="use", type="String", domain="Use")])
    api.da.ListDomains = lambda _: [domain]
    api.da.ListSubtypes = lambda _: {0: {"Name": "Lots", "SubtypeField": "", "Default": True,
                                         "FieldValues": {"use": (None, domain)}}}
    schema = readers._schema(description)
    assert schema.columns == [("use", "use", "String", {"R": "Retail"})]
    assert schema.domains == {"use": {"name": "Use", "kind": "coded"}}
    assert schema.subtypes is None and not schema.unread


def test_statistics_leave_out_what_a_marker_distorts(monkeypatch):
    table = [("height", 3, 1, 60), ("depth", 900, 2, 70)]
    api = Obj(management=Obj(FieldStatisticsToTable=lambda view, names, *rest: requested.extend(names)),
              ListFields=lambda _: [Obj(name=n) for n in ("Median", "Outliers", "Number_of_Unique_Values")],
              da=Obj(SearchCursor=lambda *_: nullcontext(iter(table))))
    requested = []
    monkeypatch.setitem(sys.modules, "arcpy", api)
    monkeypatch.setattr(readers, "_scratch_table", lambda: nullcontext(("", "", "")))
    marker = [{"value": -999, "count": 4}]
    fields = [{"name": "height", "distinct": None}, {"name": "depth", "distinct": None, "missing": marker},
              {"name": "slope", "distinct": 3, "missing": marker}]
    result = {"notes": [], "fields": [dict(f, type="Double", filled=9) for f in fields]}
    readers._statistics(None, result, "NUMERIC")
    height, depth, slope = result["fields"]
    assert requested == ["height", "depth"]
    assert height["stats"] == {"median": 3, "outliers": 1, "unique": 60}
    assert depth["stats"] == {"unique": 69} and "stats" not in slope
    assert result["notes"] == []


def _enterprise(shape_fields, *more, table="smt.Districts", area="", **properties):
    """Describe a layer as an enterprise geodatabase does, which writes AREA with its table before it."""
    names = [("OBJECTID", "OID"), ("SHAPE", "Geometry"), ("ZONE", "SmallInteger")]
    names += [(name, "Double") for name in (area or table + ".AREA", *shape_fields, *more)]
    return Obj(fields=[Obj(name=name, aliasName=name, type=kind, domain="") for name, kind in names], path="C:/x/dev.sde",
               catalogPath="C:/x/dev.sde\\" + table, shapeType="Polygon", shapeFieldName="SHAPE",
               areaFieldName=shape_fields[0], lengthFieldName=shape_fields[1], **properties)


@pytest.mark.parametrize("table, shape_fields, more, joined", [
    ("smt.Districts", ("SHAPE.AREA", "SHAPE.LEN"), (), False),
    ("city.smt.Districts", ("SHAPE.STArea()", "SHAPE.STLength()"), (), False),
    ("city.smt.Districts", ("st_area(shape)", "st_perimeter(shape)"), (), False),
    ("smt.Districts", ("SHAPE.AREA", "SHAPE.LEN"), ("smt.Owners.LEVEL",), True)])
def test_a_field_named_area_in_an_enterprise_geodatabase(inventory, table, shape_fields, more, joined):
    data, api = inventory
    api.Describe = lambda _: _enterprise(shape_fields, *more, table=table)
    api.da.SearchCursor = lambda _, columns: nullcontext(iter([(1, 5.0, *(2.0 for _ in more), (1, 2))]))
    data.listLayers = lambda: [_lyr("Districts")]
    data.listTables = list
    record, = readers.profile_layers(data, stats=False)
    names = [field["name"] for field in record["fields"]]
    assert [name for name in names if "(" not in name] == ["ZONE", table + ".AREA", *more]
    assert record["joined"] is joined


def test_the_area_of_the_shape_is_left_out_even_with_its_table_before_it(monkeypatch):
    names = ("OBJECTID", "smt.Lots.GIS_AREA", "smt.Lots.SHAPE_Length", "smt.Lots.LEN")
    description = Obj(catalogPath="C:/x/dev.sde\\smt.Lots", areaFieldName="smt.Lots.GIS_AREA", lengthFieldName="SHAPE.LEN",
                      fields=[Obj(name=name, aliasName=name, type="Double", domain="") for name in names])
    monkeypatch.setitem(sys.modules, "arcpy", Obj(Describe=lambda _: description, da=Obj(ListSubtypes=lambda _: {})))
    assert [column[0] for column in readers.layer_fields(None)] == ["smt.Lots.LEN"]


def test_a_join_of_enterprise_tables_is_still_a_join():
    names = ["smt.Districts.OBJECTID", "smt.Districts.AREA", "smt.Owners.AREA"]
    # The measures of the shape can stand in the list without a table.
    for more in ([], ["st_area(shape)"]):
        fields = [Obj(name=name, type="OID" if name.endswith("ID") else "Double") for name in names + more]
        assert readers._own_names(Obj(catalogPath="C:/x/dev.sde\\smt.Districts", fields=fields)) == (frozenset(), True)


def test_oracle_can_list_the_field_area_without_its_table(monkeypatch):
    monkeypatch.setitem(sys.modules, "arcpy", Obj(Describe=lambda _: _enterprise(("SHAPE.AREA", "SHAPE.LEN"), area="AREA"),
                                                  da=Obj(ListSubtypes=lambda _: {})))
    assert [column[0] for column in readers.layer_fields(None)] == ["ZONE", "AREA"]


@pytest.mark.parametrize("key", ["AREA", "smt.Districts.AREA"])
def test_the_domain_of_a_subtype_reaches_a_field_with_its_table_before_it(monkeypatch, key):
    description = _enterprise(("SHAPE.AREA", "SHAPE.LEN"))
    description.fields[3].domain = "Small"
    small, large = (Obj(name=name, domainType="Range", codedValues=None, range=(0, top), type="Double") for name, top in (("Small", 9), ("Large", 99)))
    kinds = {code: {"Name": name, "SubtypeField": "ZONE", "Default": False, "FieldValues": {key: (None, domain)}}
             for code, name, domain in ((1, "Homes", small), (2, "Shops", large))}
    monkeypatch.setitem(sys.modules, "arcpy", Obj(Describe=lambda _: description, da=Obj(ListSubtypes=lambda _: kinds, ListDomains=lambda _: [small, large])))
    schema = readers.layer_schema(None)
    assert schema.domains == {"smt.Districts.AREA": {"varies_by_subtype": True}} and set(schema.certain) == {"ZONE"}
