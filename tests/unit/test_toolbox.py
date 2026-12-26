# SPDX-License-Identifier: Apache-2.0
"""Form scenarios against an in-memory map and a real temporary output directory."""
import contextlib
import importlib.util
import json
import sys
import types
from importlib.machinery import SourceFileLoader
from pathlib import Path
from types import SimpleNamespace as Obj

import pytest

TOOL = Path(__file__).resolve().parents[2].joinpath("src", "suggest_metadata.pyt")


class FormInput:
    def __init__(self, **spec):
        self.__dict__.update(spec)
        self.altered = self.hasBeenValidated = False
        self.value = self.values = None
        self.filter = Obj()

    @property
    def valueAsText(self):
        return None if self.value is None else str(self.value)


class Page(Obj):
    isReadOnly = False


def new_tool(monkeypatch, api):
    monkeypatch.setitem(sys.modules, "arcpy", api)
    source = SourceFileLoader("inventory_tool", str(TOOL))
    descriptor = importlib.util.spec_from_loader(source.name, source)
    loaded = importlib.util.module_from_spec(descriptor)
    source.exec_module(loaded)
    return loaded


@pytest.fixture
def session(tmp_path, monkeypatch):
    selected_ids = {2}
    target = Obj(longName="Sites", name="Sites", metadata=Page(),
                 getDefinition=lambda version: Obj(serviceTableID=9), getSelectionSet=selected_ids.copy,
                 setSelectionSet=lambda indices, _: selected_ids.update(indices))
    survey = Obj(metadata=Page(), name="Survey", listTables=lambda: [target], listLayers=list)
    project = Obj(listMaps=lambda: [survey], homeFolder=str(tmp_path))
    transient = Obj()

    def prepare(item, name):
        assert item is target and name != item.name
        transient.removed = False
        transient.selection = selected_ids.copy()
        return Obj(getOutput=lambda index: transient)

    def clear(item, operation):
        assert item is transient and operation == "CLEAR_SELECTION"
        item.selection = None

    @contextlib.contextmanager
    def records(item, headings):
        assert item is transient and not item.removed and item.selection is None
        assert selected_ids == {2}
        assert headings == ["kind", "mobile"]
        yield iter([("Open", "not for disclosure"), ("Closed", None)])

    def noop(*args):
        return None

    fields = [Obj(name=k, aliasName=k, type="String", domain="") for k in ("kind", "mobile")]
    api = Obj(
        Parameter=FormInput, Describe=lambda _: Obj(fields=fields), ExecuteError=RuntimeError,
        mp=Obj(ArcGISProject=lambda target: project), da=Obj(SearchCursor=records),
        env=Obj(autoCancelling=True, isCancelled=False), EnvManager=lambda **kw: contextlib.nullcontext(),
        LogHistory=contextlib.nullcontext, LogMetadata=contextlib.nullcontext, SetProgressor=noop,
        ResetProgressor=noop, SetProgressorLabel=noop,
        management=Obj(MakeTableView=prepare, SelectLayerByAttribute=clear,
                       Delete=lambda item: setattr(item, "removed", True)),
    )
    module = new_tool(monkeypatch, api)
    module.ORG_DEFAULTS = tmp_path / "shared.json"
    (operation,) = module.Toolbox().tools
    form = operation()
    fields_in_order = form.getParameterInfo()
    lookup = {item.name: item for item in fields_in_order}
    lookup["map"].altered = True
    for key, value in {"map": survey.name, "owner": "Asset office", "purpose_en": "Document inspections.",
                           "title_en": "Inspection sites", "classification": "Public", "update_frequency": "Monthly",
                           "topic_category": "location", "licence_id": "CC0-1.0"}.items():
        lookup[key].value = value
    events = []
    channel = Obj(**{key: events.append for key in ("addMessage", "addWarningMessage", "addErrorMessage")})
    folder = tmp_path / "metadata"
    return Obj(toolbox=module, m=survey, table=target, arcpy=api, tool=form, view=transient,
               ps=fields_in_order, params=lookup, selection=selected_ids, log=events,
               answers=folder / "Survey.json", profile=folder / "Survey.profile.json",
               run=lambda: form.execute(fields_in_order, channel))


def test_generated_profile_respects_table_and_form_state(session, tmp_path):
    assert session.ps[0].value == str(tmp_path) and session.ps[0].displayName == "Output folder"
    session.run()
    record, = json.loads(session.profile.read_bytes())["layers"]
    assert record["id"] == 9 and record["count"] == 2
    assert record["fields"][1]["personal"] and session.selection == {2}
    assert session.view.removed and session.arcpy.env.autoCancelling
    assert "not for disclosure" not in repr((record, session.table.metadata, session.m.metadata, session.log))
    assert session.table.metadata.title == "Sites"


def test_project_metadata_cannot_change_the_dataset(session):
    cim = Obj(useSourceMetadata=True, serviceTableID=9)
    session.table.metadata.isReadOnly = True
    session.table.getDefinition = lambda _: cim
    session.table.setDefinition = lambda state: setattr(session.table.metadata, "isReadOnly", state.useSourceMetadata)
    session.run()
    assert not cim.useSourceMetadata
    assert "<p>2 records \u00b7 Asset office" in session.table.metadata.description


def test_no_imports_from_the_search_path(monkeypatch):
    path = list(sys.path)
    monkeypatch.setitem(sys.modules, "mdgen", Obj())
    tool = new_tool(monkeypatch, Obj())
    assert sys.path == path
    assert Path(tool.mdgen.__file__).parent == TOOL.parent / "metadata_author"


def test_saved_answer_priority_and_field_provenance(session):
    session.toolbox.ORG_DEFAULTS.write_text('{"update_frequency":"Weekly","owner":"Shared"}')
    session.profile.parent.mkdir()
    shared = {"owner": "Area", "fields": {"KIND": {"meaning_en": "Inspection phase"}}}
    (session.profile.parent / "defaults.json").write_text(json.dumps(shared))
    session.answers.write_text('{"owner":"Local"}')
    session.tool.updateParameters(session.ps)
    assert session.params["owner"].value == "Local"
    assert session.params["update_frequency"].value == "Weekly"
    assert session.params["fields"].values[0][2] == "Inspection phase"
    assert session.params["title_en"].value is None


@pytest.mark.parametrize("bad_name", ["con", "aux.xml", "NUL", "aux ", "COM\u00b9", "CONIN$", "LPT7", "X.", "Defaults",
                                     "A.Profile", "a/b", "a\\b", "x\n", "c:x", "../other"])
def test_output_safety(session, bad_name):
    session.m.name = bad_name
    session.params["map"].value = bad_name
    with pytest.raises(RuntimeError):
        session.run()
    assert not session.profile.parent.exists()


@pytest.mark.parametrize("case", ["cancel", "cursor", "owner", "keywords_en", "unit"])
def test_preflight_keeps_existing_metadata(session, case):
    session.answers.parent.mkdir()
    session.answers.write_bytes(b"{}")
    session.profile.write_bytes(b"old profile")
    if case == "cancel":
        session.arcpy.env.isCancelled = True
        session.run()
    else:
        if case == "cursor":
            def broken(*args):
                raise OSError("private diagnostic")
            session.arcpy.da.SearchCursor = broken
        elif case == "unit":
            session.params["units"].values = [["Sites", "kind", "\u03be"]]
        else:
            session.params[case].value = "" if case == "owner" else "\u03be"
        with pytest.raises(RuntimeError):
            session.run()
    assert session.answers.read_bytes() == b"{}" and session.profile.read_bytes() == b"old profile"
    assert not vars(session.table.metadata) and not vars(session.m.metadata)
    assert "private diagnostic" not in str(session.log)


def test_duplicate_table_paths_stop_before_profiling(session):
    session.m.listTables = lambda: [session.table, session.table]
    with pytest.raises(RuntimeError, match="Metadata not changed"):
        session.run()
    assert "unique full name" in repr(session.log)
    assert not session.answers.parent.exists()
    assert not vars(session.m.metadata)


@pytest.mark.parametrize("key,value", [
    ("classification", "Private label"), ("topic_category", "Bad topic"), ("ai_use", "Maybe"),
    ("licence_id", "Unknown"), ("licence", "Custom"), ("source_url", "https://example.invalid/?token=marker"),
    ("purpose_en", "\u041a\u0430\u0440\u0442\u0430"), ("source_url", "https://user@example.invalid"),
])
def test_invalid_form_preserves_project_and_files(session, key, value):
    session.params[key].value = value
    with pytest.raises(RuntimeError, match="Metadata not changed"):
        session.run()
    assert not vars(session.m.metadata) and not session.answers.exists()
    assert value not in repr(session.log)


@pytest.mark.parametrize("bad", ["{", "[]", '{"fields":42}', '{"fields":{"x":{"unit":[]}}}', '{"keywords_en":[1]}'])
@pytest.mark.parametrize("file", ["defaults.json", "Survey.json"])
def test_invalid_configuration_is_not_overwritten(session, bad, file):
    session.answers.parent.mkdir()
    path = session.answers.parent / file
    path.write_text(bad, encoding="utf-8")
    with pytest.raises(RuntimeError, match="Metadata not changed"):
        session.run()
    session.tool.updateParameters(session.ps)
    assert not session.params["owner"].value
    assert path.read_text(encoding="utf-8") == bad
    assert not session.profile.exists() and not vars(session.m.metadata)


@pytest.mark.parametrize("first,second", [("licence", "licence_id"), ("licence_id", "licence")])
def test_licence_precedence_is_atomic(session, first, second):
    data = {"licence": "Team use", "licence_id": "CC0-1.0"}
    session.toolbox.ORG_DEFAULTS.write_text(json.dumps({first: data[first]}))
    session.answers.parent.mkdir()
    folder = session.answers.parent / "defaults.json"
    folder.write_text(json.dumps({second: data[second]}))
    session.tool.updateParameters(session.ps)
    assert session.params[second].value == data[second] and not session.params[first].value
    session.answers.write_text(json.dumps({first: data[first]}))
    session.tool.updateParameters(session.ps)
    assert session.params[first].value == data[first] and not session.params[second].value


def test_case_collisions_are_blocked(session):
    session.toolbox.current().listMaps = lambda: [session.m, types.SimpleNamespace(name="SURVEY")]
    with pytest.raises(RuntimeError, match="Metadata not changed"):
        session.run()
    assert not session.answers.exists()


def test_cancel_after_profile_before_writing(session, monkeypatch):
    original = session.toolbox.profile.profile_doc
    def cancel(*args):
        doc = original(*args)
        session.arcpy.env.isCancelled = True
        return doc
    monkeypatch.setattr(session.toolbox.profile, "profile_doc", cancel)
    session.run()
    assert not session.answers.exists() and not session.profile.exists()
    assert not vars(session.m.metadata) and session.arcpy.env.autoCancelling


@pytest.mark.parametrize("existing", [False, True])
def test_pair_failure_restores_outputs(session, monkeypatch, existing):
    s = session
    if existing:
        s.run()
        before = (s.answers.read_bytes(), s.profile.read_bytes())
    original = s.toolbox.os.replace
    def replace(src, dst):
        if Path(dst) == s.profile:
            raise PermissionError("Private test marker")
        original(src, dst)
    monkeypatch.setattr(s.toolbox.os, "replace", replace)
    s.params["title_en"].value = "Updated"
    with pytest.raises(RuntimeError):
        s.run()
    assert "Private test marker" not in repr(s.log)
    if existing:
        assert (s.answers.read_bytes(), s.profile.read_bytes()) == before
    else:
        assert not s.answers.exists() and not s.profile.exists()
    assert not list(s.answers.parent.glob(".metadata_*"))


def test_read_only_table_and_private_path(session):
    session.table.metadata.isReadOnly = True
    session.run()
    assert "title" not in vars(session.table.metadata) and session.answers.exists()
    assert "cannot be edited" in repr(session.log)
    assert str(session.answers.parent) not in "\n".join(session.log)


def test_selection_restored_even_when_clear_raises(session):
    def fail(*_):
        session.selection.clear()
        raise RuntimeError("Private test marker")
    session.arcpy.management.SelectLayerByAttribute = fail
    with pytest.raises(RuntimeError):
        session.run()
    assert session.selection == {2} and "Private test marker" not in repr(session.log)
    assert session.view.removed
    assert not session.answers.exists()


def test_map_read_only_blocks_both_outputs(session):
    session.m.metadata.isReadOnly = True
    with pytest.raises(RuntimeError):
        session.run()
    assert not session.answers.exists() and not session.profile.exists()
    assert not vars(session.table.metadata)


def test_inherited_read_only_table_restores_original_mode(session):
    cim = types.SimpleNamespace(useSourceMetadata=True, serviceTableID=9)
    session.table.getDefinition = lambda _: cim
    session.table.setDefinition = lambda _: None
    session.table.metadata.isReadOnly = True
    session.run()
    assert cim.useSourceMetadata and "cannot be edited" in repr(session.log)


def test_locked_item_does_not_expose_backend_error(session):
    def deny(_):
        raise RuntimeError("Private test marker")
    session.table.getDefinition = deny
    session.run()
    assert "cannot be edited" in repr(session.log) and "Private test marker" not in repr(session.log)
    assert session.answers.exists() and not vars(session.table.metadata)


@pytest.mark.parametrize("origin", ["author", "defaults"])
def test_sensitive_field_meaning_hides_values_before_profiling(session, origin):
    if origin == "author":
        session.params["fields"].values = [["Sites", "kind", "Owner name"]]
    else:
        session.toolbox.ORG_DEFAULTS.write_text(json.dumps({"fields": {"kind": {"meaning_en": "Employee ID"}}}))
    session.run()
    output = session.profile.read_text(encoding="utf-8") + session.table.metadata.description
    assert "Open" not in output and "Closed" not in output
    assert all(f["personal"] for f in json.loads(session.profile.read_bytes())["layers"][0]["fields"])


def test_sensitive_layer_name_never_reaches_messages(session):
    session.table.longName = "Sites test@example.invalid"
    with pytest.raises(RuntimeError, match="Metadata not changed"):
        session.run()
    assert "example.invalid" not in repr(session.log) and not session.profile.exists()


def test_actual_second_run_uses_exact_saved_answers(session):
    s = session
    s.params["fields"].values = [["Sites", "kind", "Site status"]]
    s.run()
    original = s.answers.read_bytes(), s.profile.read_bytes()
    s.tool.updateParameters(s.ps)
    s.run()
    assert (s.answers.read_bytes(), s.profile.read_bytes()) == original
    assert s.selection == {2} and s.arcpy.env.autoCancelling


@pytest.mark.parametrize("after", [1, 2])
@pytest.mark.parametrize("existing", [False, True])
def test_cancellation_during_file_commit(session, monkeypatch, after, existing):
    s = session
    if existing:
        s.run()
    paths = [s.answers, s.profile]

    def snapshot():
        return [p.read_bytes() if p.exists() else None for p in paths], repr((s.m.metadata, s.table.metadata))

    before = snapshot()
    original = s.toolbox.os.replace
    writes = []

    def interrupt(src, dst):
        original(src, dst)
        if Path(src).suffix == ".json":
            writes.append(dst)
            if len(writes) == after:
                s.arcpy.env.isCancelled = True

    monkeypatch.setattr(s.toolbox.os, "replace", interrupt)
    s.params["title_en"].value = "New title"
    s.run()
    assert writes == paths[:after] and snapshot() == before
    assert "Cancelled" in repr(s.log) and s.selection == {2}
    assert not list(s.answers.parent.glob(".metadata_*"))


@pytest.mark.parametrize("field,value", [("meaning", "test@example.invalid"), ("unit", "050-123-4567"),
                                         ("purpose_en", "ID 1012345678"), ("keywords_en", "test@example.invalid")])
def test_private_text_never_reaches_metadata_or_messages(session, field, value):
    if field in ("meaning", "unit"):
        session.params["fields" if field == "meaning" else "units"].values = [["Sites", "kind", value]]
    else:
        session.params[field].value = value
    with pytest.raises(RuntimeError, match="Metadata not changed"):
        session.run()
    assert not session.answers.exists() and not session.profile.exists()
    assert not vars(session.m.metadata) and not vars(session.table.metadata)
    assert value not in repr(session.log)


def test_units_are_asked_only_for_measured_fields(session):
    session.arcpy.Describe = lambda _: Obj(fields=[
        Obj(name=name, aliasName=name, type=kind, domain="") for name, kind in (
            ("kind", "String"), ("depth", "Double"), ("height_m", "Double"), ("site_id", "Integer"),
            ("opened", "Date"), ("zone", "String"))])
    session.answers.parent.mkdir()
    saved = {"fields": {"Sites/zone": {"unit": "km"}, "Sites/depth": {"meaning_en": "Well depth", "unit": "ft"}}}
    session.answers.write_text(json.dumps(saved))
    session.tool.updateParameters(session.ps)
    assert [row[1] for row in session.params["fields"].values] == [
        "kind", "depth", "height_m", "site_id", "opened", "zone"]
    # A unit saved for a text field by an earlier version stays visible so that it can be removed.
    assert session.params["units"].values == [
        ["Sites", "depth", "ft"], ["Sites", "height_m", "m"], ["Sites", "zone", "km"]]


def test_both_field_tables_are_saved_as_one_answer(session):
    session.params["fields"].values = [["Sites", "kind", "Site status"]]
    session.params["units"].values = [["Sites", "kind", "km"]]
    session.run()
    assert json.loads(session.answers.read_bytes())["fields"] == {
        "Sites/kind": {"meaning_en": "Site status", "unit": "km"}}
    session.tool.updateParameters(session.ps)
    assert session.params["units"].values == [["Sites", "kind", "km"]]


def test_new_parameter_is_last_so_positions_stay_the_same(session):
    assert [p.name for p in session.ps[-5:]] == ["fields", "statistics", "geometry_check", "units", "prohibit_copying"]


def test_a_shared_default_is_named_as_the_basis(session):
    session.answers.parent.mkdir()
    (session.answers.parent / "defaults.json").write_text('{"fields": {"kind": {"meaning_en": "Site status"}}}')
    session.run()
    field = json.loads(session.profile.read_bytes())["layers"][0]["fields"][0]
    assert field["meaning"]["basis"] == "shared defaults"


def test_source_metadata_mode_cannot_silently_remain_enabled(session):
    session.table.getDefinition = lambda _: types.SimpleNamespace(useSourceMetadata=True, serviceTableID=9)
    session.table.setDefinition = lambda _: None
    session.run()
    assert not vars(session.table.metadata)
    assert "cannot be edited" in repr(session.log)


def test_explicit_contact_is_allowed_but_never_logged(session):
    contact = "team@example.invalid"
    session.params["contact"].value = contact
    session.run()
    assert json.loads(session.answers.read_bytes())["contact"] == contact
    assert contact not in repr(session.log)


def test_one_table_enumeration_per_form_refresh_and_run(session):
    calls = []

    def tables():
        calls.append(1)
        return [session.table]

    session.m.listTables = tables
    session.run()
    assert len(calls) == 1 and session.selection == {2}
    session.tool.updateParameters(session.ps)
    assert len(calls) == 2 and session.selection == {2}
    session.run()
    assert len(calls) == 3 and session.selection == {2}


def test_selection_provider_error_is_private(session):
    def fail():
        raise RuntimeError("private-provider-detail")

    session.table.getSelectionSet = fail
    session.tool.updateParameters(session.ps)
    assert not session.params["owner"].value
    for name, value in (("title_en", "Survey"), ("purpose_en", "Counts"), ("classification", "Public"),
                        ("owner", "Team"), ("update_frequency", "Daily"), ("licence_id", "CC0-1.0"),
                        ("topic_category", "location")):
        session.params[name].value = value
    with pytest.raises(RuntimeError) as error:
        session.run()
    assert "private-provider-detail" not in repr((session.log, str(error.value)))
    assert not session.answers.exists() and not vars(session.m.metadata)


def test_changing_the_map_discards_other_answers_and_fields(session):
    session.params["fields"].values = [["Sites", "kind", "Site status"]]
    session.run()
    project = session.toolbox.current()
    second = types.SimpleNamespace(name="Other", listTables=list, listLayers=list)
    project.listMaps = lambda: [session.m, second]
    session.params["map"].value = second.name
    session.tool.updateParameters(session.ps)
    assert not session.params["title_en"].value and not session.params["fields"].values
    session.params["map"].value = session.m.name
    session.tool.updateParameters(session.ps)
    assert session.params["title_en"].value == "Inspection sites"
    assert session.params["fields"].values[0][2] == "Site status"
    assert session.selection == {2}


@pytest.mark.parametrize("field,value", [("keywords_en", "050,123,4567"), ("keywords_en", "050\u060c123\u060c4567"),
                                         ("contact", "Team ID 1012345678"), ("contact", "Team 050-123-4567")])
def test_private_number_in_contact_or_comma_delimited_keywords(session, field, value):
    session.params[field].value = value
    with pytest.raises(RuntimeError, match="Metadata not changed"):
        session.run()
    assert not session.profile.exists() and not vars(session.m.metadata)
    assert value not in repr(session.log)


def test_cleanup_failure_after_commit_does_not_report_no_changes(session):
    def fail_after_commit():
        if session.answers.exists():
            raise RuntimeError("private-provider-detail")
        return session.selection.copy()

    session.table.getSelectionSet = fail_after_commit
    with pytest.raises(RuntimeError) as error:
        session.run()
    assert session.answers.exists() and session.profile.exists()
    assert "Metadata not changed" not in str(error.value)
    assert "private-provider-detail" not in repr((session.log, str(error.value)))
    assert "verify" in str(error.value).lower()


def test_rechecking_selection_cannot_leak_a_provider_message(session):
    calls = []

    def read_selection():
        calls.append(1)
        if len(calls) == 2:
            raise RuntimeError("private-provider-detail")
        return {2}

    session.table.getSelectionSet = read_selection
    with pytest.raises(RuntimeError, match="Metadata not changed") as error:
        session.run()
    assert "private-provider-detail" not in repr((str(error.value), session.log))
    assert not session.answers.exists() and not vars(session.m.metadata)


def test_read_only_project_blocks_a_writable_looking_map_before_scanning(session):
    session.run()
    pair = session.answers.read_bytes(), session.profile.read_bytes()
    title = session.m.metadata.title
    session.toolbox.current().isReadOnly = True
    session.params["title_en"].value = "Second version"
    session.arcpy.da.SearchCursor = lambda *_: pytest.fail("Opened a cursor in a read-only project")
    with pytest.raises(RuntimeError, match="writable project copy"):
        session.run()
    assert session.m.metadata.title == title
    assert pair == (session.answers.read_bytes(), session.profile.read_bytes())


def test_title_symbols_that_a_portal_rejects(session):
    session.params["title_en"].value = "Cost + benefit"
    with pytest.raises(RuntimeError, match="portal item"):
        session.run()
    assert not session.answers.exists()


def test_the_second_run_says_what_changed(session):
    session.run()
    assert "Changed since" not in session.table.metadata.description
    old = json.loads(session.profile.read_text())
    old["layers"][0]["count"] = 5
    old["layers"][0]["fields"][0]["name"] = "old_kind"
    session.profile.write_text(json.dumps(old))
    session.run()
    text = session.table.metadata.description
    assert "2 records, 3 fewer than before" in text and "New field: kind" in text and "Removed field: old_kind" in text


def test_forbidding_copies_beside_an_open_licence_gives_a_warning(session):
    box = session.params["prohibit_copying"]
    assert box.value is False
    box.value = True
    warnings = []
    box.setWarningMessage = warnings.append
    session.tool.updateMessages(session.ps)
    session.run()
    assert "lets anyone copy" in warnings[0] and warnings[0] in session.log
    assert "is prohibited" in session.table.metadata.accessConstraints


def test_a_later_shared_ban_reaches_a_map_that_ran_before(session):
    session.run()
    assert "prohibit_copying" not in json.loads(session.answers.read_text())
    (session.answers.parent / "defaults.json").write_text('{"prohibit_copying": true}')
    session.params["prohibit_copying"].value = False
    session.run()
    assert json.loads(session.answers.read_text())["prohibit_copying"] is False


def test_the_box_against_copying_comes_back_and_can_be_unticked(session):
    session.answers.parent.mkdir()
    (session.answers.parent / "defaults.json").write_text('{"prohibit_copying": true}')
    session.tool.updateParameters(session.ps)
    assert session.params["prohibit_copying"].value is True
    session.answers.write_text('{"prohibit_copying": false}')
    session.tool.updateParameters(session.ps)
    assert session.params["prohibit_copying"].value is False
    session.answers.write_text('{"prohibit_copying": "yes"}')
    session.tool.updateParameters(session.ps)
    errors = []
    session.params["map"].setErrorMessage = errors.append
    session.tool.updateMessages(session.ps)
    assert len(errors) == 1 and "JSON" in errors[0]


def _picture(name, **kind):
    return Obj(longName=name, name=name, isFeatureLayer=False, **(kind or {"isRasterLayer": True}))


def test_layers_left_out_are_named_before_and_during_a_run(session):
    warnings = []
    session.params["map"].setWarningMessage = warnings.append
    session.params["licence_id"].setWarningMessage = warnings.append
    session.run()
    session.tool.updateParameters(session.ps)
    session.tool.updateMessages(session.ps)
    assert not warnings and not any("Left out" in text for text in session.log)

    session.m.listLayers = lambda: [_picture("Aerial 2025"), _picture("Buildings 3D", isSceneLayer=True)]
    # ArcGIS can create a new tool object for every call.
    session.toolbox.SuggestMetadata().updateParameters(session.ps)
    session.toolbox.SuggestMetadata().updateMessages(session.ps)
    expected = ("Left out, because the tool describes only feature layers and tables. "
                "Imagery: Aerial 2025. Other layers: Buildings 3D.")
    assert warnings == [expected]
    session.run()
    assert expected in session.log
    assert "Aerial" not in session.profile.read_text(encoding="utf-8")


def test_a_form_error_reaches_a_new_tool_object_and_goes_away(session):
    errors = []
    session.params["map"].setErrorMessage = errors.append
    session.params["licence_id"].setWarningMessage = session.params["map"].setWarningMessage = errors.append
    session.m.name = session.params["map"].value = "Defaults"
    new = session.toolbox.SuggestMetadata
    new().updateParameters(session.ps)
    new().updateMessages(session.ps)
    assert len(errors) == 1 and "Rename the map" in errors[0]
    session.m.name = session.params["map"].value = "Survey"
    new().updateMessages(session.ps)
    new().updateParameters(session.ps)
    new().updateMessages(session.ps)
    assert len(errors) == 1


def test_a_map_of_imagery_alone_says_that_nothing_is_described(session):
    session.m.listLayers = lambda: [_picture("Aerial 2025")]
    session.m.listTables = list
    session.run()
    assert any(text.startswith("This map has no feature layer or table to describe. Left out") for text in session.log)


def test_names_of_left_out_layers_stay_private_and_short(session):
    private = ["Contact 0501234567", "someone@example.invalid", "https://example.invalid/x?token=abc", "Two\nlines", "x" * 200, "gis.internal.example/arcgis/Aerial", "C:\\Users\\someone\\a.tif",
               "\\\\server01\\share\\a.tif", "10.1.2.3", "maps.internal.example", "",
               "Photos\\\\\\server01\\share\\a.tif", "gisserver.local", "example.com",
               "gisserver.local_Aerial", "maps.agency.example_2025", "example.sa"]
    session.m.listLayers = lambda: [_picture(name) for name in [*private, *(f"Sheet {n}" for n in range(8))]]
    session.run()
    text = next(text for text in session.log if "Left out" in text)
    assert text.endswith("Imagery: Sheet 0, Sheet 1, Sheet 2, Sheet 3, Sheet 4, 20 more.")
    session.log.clear()
    session.m.listLayers = lambda: [_picture(name) for name in private]
    session.run()
    text = next(text for text in session.log if "Left out" in text)
    assert text.endswith("Imagery: 17.") and not any(name in text for name in private if name)


@pytest.mark.parametrize("kind", [RuntimeError, TypeError, NameError])
def test_a_failure_while_naming_layers_does_not_stop_the_run(session, monkeypatch, kind):
    def fail(_):
        raise kind("private-provider-detail")

    monkeypatch.setattr(session.toolbox.readers, "left_out", fail)
    session.run()
    assert session.profile.exists() and "private-provider-detail" not in repr(session.log)


def test_a_layer_without_a_readable_name_is_counted(session):
    session.m.listLayers = lambda: [Obj(isFeatureLayer=False), _picture("Aerial.2025.tif")]
    session.run()
    assert any(text.endswith("Imagery: Aerial.2025.tif. Other layers: 1.") for text in session.log)


def test_one_layer_that_fails_does_not_hide_the_others(session):
    class Broken:
        isFeatureLayer = False

        @property
        def longName(self):
            raise NameError("private-provider-detail")

        isRasterLayer = longName

    session.m.listLayers = lambda: [_picture("Aerial 2025"), Broken()]
    session.m.listTables = list
    session.run()
    assert any(text.startswith("This map has no feature layer") and text.endswith("Imagery: Aerial 2025. Other layers: 1.")
               for text in session.log)
    assert "private-provider-detail" not in repr(session.log)


def test_the_profile_holds_the_released_version(session):
    session.run()
    version = json.loads(session.profile.read_bytes())["tool"]
    assert version == session.toolbox.TOOL_VERSION and len(version.split(".")) == 3
    assert f"version {version}," in (TOOL.parents[1] / "README.md").read_text(encoding="utf-8")
