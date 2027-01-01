# SPDX-License-Identifier: Apache-2.0
"""Check the comparison of the enterprise test without ArcGIS Pro."""
import contextlib
import importlib
import json
import sys
import types
from pathlib import Path

import pytest


@pytest.fixture
def enterprise(monkeypatch):
    api = types.ModuleType("arcpy")
    api.metadata = types.ModuleType("arcpy.metadata")
    monkeypatch.setitem(sys.modules, "arcpy", api)
    monkeypatch.setitem(sys.modules, "arcpy.metadata", api.metadata)
    monkeypatch.syspath_prepend(str(Path(__file__).parent))
    for name in ("enterprise_pro", "smoke_pro"):
        monkeypatch.delitem(sys.modules, name, raising=False)
    module = importlib.import_module("enterprise_pro")
    yield module
    for name in ("enterprise_pro", "smoke_pro"):
        sys.modules.pop(name, None)


def _profile(owner, *fields, count=3):
    return json.dumps({"layers": [{"name": owner + "Buildings", "id": len(owner), "count": count,
                                   "fields": [{"name": name, "type": kind} for name, kind in fields]}]})


def test_owner_and_letter_case_are_no_difference(enterprise):
    control = _profile("", ("AREA", "Double"))
    for owner in ("city.smt.", "SMT.", "CITY.SMT."):
        assert enterprise.differences(control, _profile(owner, ("area", "Double"))) == []


def test_lost_field_other_type_and_other_count_are_reported(enterprise):
    control = _profile("", ("AREA", "Double"), ("FLOORS", "SmallInteger"))
    found = enterprise.differences(control, _profile("SMT.", ("FLOORS", "Double"), count=2))
    assert len(found) == 3 and any("buildings.area: only in file" in line for line in found)


def test_leaks_name_the_kind_and_not_the_value(enterprise):
    assert enterprise.leaks(["Layer smt.Visits"], {"user": "SMT", "server": "db.example.org", "database": ""}) == ["user"]
    assert enterprise.leaks(["Smtp settings"], {"user": "smt"}) == []


def test_buildings_stand_in_the_district_that_they_name(enterprise):
    for number in range(1200):
        x, y = enterprise.shape("Buildings", number, None)
        district = 600_000 + 1000 * int(enterprise.values("Buildings", number)["DIST_ID"][2:])
        assert district < x < district + 1000 and 2_700_000 < y < 2_701_000


def test_list_of_broken_rules_is_read_without_the_owner(enterprise):
    text = "layer,object_id,field,broken_rule\r\nSMT.VISITS,7,VISIT_DATE,Value outside the allowed range\r\n"
    assert enterprise.listed(text) == {("visits", "visit_date", "Value outside the allowed range"): {7}}


def test_only_the_planned_rows_break_a_rule(enterprise):
    rows = [enterprise.values("Buildings", number) for number in range(300)]
    assert [n for n, row in enumerate(rows) if not 1 <= row["FLOORS"] <= 50 or row["BLDG_STATUS"] not in (1, 2)] == [11, 14]
    assert all(row["FLOORS"] < 8 for row in (rows[11], rows[14]))
    early = [n for n in range(600) if enterprise.values("Visits", n)["VISIT_DATE"] < enterprise.dt.datetime(2020, 2, 1)]
    assert early == list(range(0, 600, 60))


def test_field_with_its_table_before_it_is_found(enterprise):
    fields = [types.SimpleNamespace(name=name) for name in ("OBJECTID", "city.smt.Districts.AREA", "SHAPE.AREA", "area_km2")]
    enterprise.arcpy.ListFields = lambda path: fields
    assert enterprise.real_names("x", ["AREA", "AREA_KM2"]) == {"AREA": "city.smt.Districts.AREA", "AREA_KM2": "area_km2"}


def test_times_of_editor_tracking_are_not_compared(enterprise):
    def profile(day, kind="Date"):
        doc = json.loads(_profile("", ("CREATED_DATE", kind), ("BUILD_DATE", "Date")))
        doc["layers"][0]["fields"][0]["range"] = [day, day]
        return json.dumps(doc)

    assert enterprise.differences(profile("2026-01-01"), profile("2026-01-02")) == []
    assert len(enterprise.differences(profile("2026-01-01"), profile("2026-01-02", "String"))) == 1


def test_only_the_meaning_of_status_is_a_known_limit(enterprise):
    lines = ["visits.status meaning: file 'a', enterprise 'b'", "visits.status count: file 1, enterprise 2", "buildings joined: file False, enterprise True"]
    assert enterprise.known_limits(lines, ["visits.status"]) == (lines[1:], lines[:1])


def test_the_owner_is_allowed_only_before_area(enterprise):
    text = "city.smt.Districts.AREA and city.smt.Visits"
    assert enterprise.leaks([enterprise.without_field_owner("city.smt.Districts.AREA")], {"user": "smt"}) == []
    assert enterprise.leaks([enterprise.without_field_owner(text)], {"user": "smt"}) == ["user"]
    assert enterprise.differences(_profile("", ("AREA", "Double")), _profile("SMT.", ("SMT.BUILDINGS.AREA", "Double"))) == []


def test_what_could_not_be_removed_is_named_without_the_owner(enterprise, monkeypatch):
    def refuse(*_):
        raise RuntimeError("ERROR 000464 on db.example.org")

    enterprise.arcpy.management = types.SimpleNamespace(ClearWorkspaceCache=lambda: None, Delete=refuse, DeleteDomain=refuse)
    enterprise.arcpy.ExecuteError = RuntimeError
    ticks = iter((0, 31))
    monkeypatch.setattr(enterprise.time, "monotonic", lambda: next(ticks))
    left = enterprise.remove("x.sde", [("dataset", "x.sde/city.smt.Planning")])
    assert left == ["Planning RuntimeError ERROR 000464"]


@pytest.mark.parametrize("fault, shown", [(None, "DONE removed all test data"), (RuntimeError("cannot open db.example.org"), "Last look at the database")])
def test_an_error_of_the_last_look_does_not_show_the_server(enterprise, monkeypatch, capsys, tmp_path, fault, shown):
    looks = iter(([], fault or []))

    def present(_):
        found = next(looks)
        if isinstance(found, Exception):
            raise found
        return found

    manage = types.SimpleNamespace(ClearWorkspaceCache=lambda: None)
    vars(enterprise.arcpy).update(management=manage, Describe=lambda _: types.SimpleNamespace(workspaceType="RemoteDatabase"),
                                  EnvManager=lambda **_: contextlib.nullcontext())
    for name, value in {"present": present, "run": lambda *_: [], "remove": lambda *_: []}.items():
        monkeypatch.setattr(enterprise, name, value)
    monkeypatch.setattr(sys, "argv", ["x", str(tmp_path / "x.sde")])
    with contextlib.nullcontext() if fault is None else pytest.raises(SystemExit):
        enterprise.main()
    output = capsys.readouterr().out
    assert shown in output and "example.org" not in output and ("DONE" in output) is (fault is None)


def test_an_error_at_the_start_does_not_show_the_server(enterprise, monkeypatch, tmp_path):
    def refuse(_):
        raise RuntimeError("cannot open db.example.org")

    enterprise.arcpy.Describe = refuse
    monkeypatch.setattr(sys, "argv", ["x", str(tmp_path / "x.sde")])
    with pytest.raises(SystemExit) as stop:
        enterprise.main()
    assert "Start: stopped with RuntimeError" in str(stop.value) and "example.org" not in str(stop.value)
