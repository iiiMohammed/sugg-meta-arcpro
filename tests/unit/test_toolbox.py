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
from xml.etree import ElementTree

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
    operation = module.Toolbox().tools[0]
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


@pytest.mark.parametrize("text, personal", [("Whether the site can be visited", False), ("Name of the site owner", True)])
def test_a_definition_in_the_source_reaches_the_form_and_the_profile(session, text, personal):
    describe = session.arcpy.Describe
    session.arcpy.Describe = lambda item: Obj(**vars(describe(item)), catalogPath="C:/data/sites.gdb/Sites")
    xml = f"<metadata><eainfo><detailed><attr><attrlabl>KIND</attrlabl><attrdef>{text}</attrdef></attr></detailed></eainfo></metadata>"
    session.arcpy.metadata = Obj(Metadata=lambda path: Obj(xml=xml))
    proposal = session.toolbox._proposals([session.table], {})["Sites", "kind"]
    assert proposal["meaning_en"] == text and proposal["personal"] == personal
    session.run()
    saved = session.profile.read_text(encoding="utf-8")
    field = json.loads(saved)["layers"][0]["fields"][0]
    assert field["meaning"] == {"text": text, "unit": "", "basis": "source metadata"} and field["personal"] == personal
    assert "Open" not in saved + session.table.metadata.description and "_definition" not in saved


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
    assert [p.name for p in session.ps[-14:]] == [
        "fields", "statistics", "geometry_check", "units", "prohibit_copying",
        "standard_files", "dataset_page", "published", "version", "downloads", "rule_checks", "shown_values", "ai_suggestions", "opened"]


def rename_alias(session, alias):
    """Give the field `kind` an alias that says nothing about its values."""
    session.arcpy.Describe(None).fields[0].aliasName = alias


def test_a_tick_shows_the_values_of_one_field_and_is_saved(session):
    rename_alias(session, "Batch")

    def shown():
        return "Open" in session.table.metadata.description and "Open" in session.profile.read_text(encoding="utf-8")

    ticks = session.params["shown_values"]
    session.run()
    session.tool.updateParameters(session.ps)
    assert ticks.values == [["Sites", "kind", "Batch (String)", False]]
    assert not shown() and "shown_values" not in json.loads(session.answers.read_bytes())
    ticks.values = [["Sites", "kind", "Batch (String)", True]]
    session.run()
    saved = json.loads(session.answers.read_bytes())
    assert shown() and list(saved["shown_values"]) == ["Sites/kind"]
    # Opening the form again keeps the tick, and another run writes the same files.
    session.tool.updateParameters(session.ps)
    assert ticks.values == [["Sites", "kind", "Batch (String)", True]]
    session.run()
    assert shown() and json.loads(session.answers.read_bytes()) == saved
    # The tick was for a field called Batch, so another alias closes the field again.
    rename_alias(session, "Reporter")
    session.run()
    assert not shown() and "shown_values" not in json.loads(session.answers.read_bytes())
    session.answers.write_text(json.dumps(saved))
    session.tool.updateParameters(session.ps)
    assert ticks.values == [["Sites", "kind", "Reporter (String)", False]]


def test_a_tick_warns_in_the_form_and_in_every_run(session):
    rename_alias(session, "Batch")
    session.run()
    session.tool.updateParameters(session.ps)
    ticks, warnings = session.params["shown_values"], []
    ticks.setWarningMessage = warnings.append
    session.tool.updateMessages(session.ps)
    assert not warnings and not any("you ticked" in text for text in session.log)
    ticks.values = [["Sites", "kind", "Batch (String)", True]]
    session.tool.updateMessages(session.ps)
    assert "kind in Sites (Batch (String))" in warnings[0] and "cannot tell whether they name people" in warnings[0]
    session.run()
    # The saved tick warns again, also when nobody touches the table.
    session.tool.updateParameters(session.ps)
    session.tool.updateMessages(session.ps)
    assert len(warnings) == 2
    session.log.clear()
    session.run()
    assert any("you ticked these fields: Sites/kind." in text for text in session.log)
    for item in (session.table, session.m):
        assert "No personal fields were found" not in item.metadata.description


def test_the_run_names_the_fields_without_a_meaning(session):
    rename_alias(session, "zq")
    session.params["fields"].values = [["Sites", "kind", ""]]
    session.run()
    assert any("No meaning yet: Sites/" in text or "only repeats the field name: Sites/" in text for text in session.log)


@pytest.mark.parametrize("name", ["SuggestMetadata", "SuggestMeanings"])
def test_every_entry_of_the_form_has_help(session, name):
    root = ElementTree.parse(TOOL.with_name(f"suggest_metadata.{name}.pyt.xml")).getroot()
    shown = {entry.get("name"): entry for entry in root.iter("param")}
    assert [(p.name, p.displayName, p.parameterType) for p in getattr(session.toolbox, name)().getParameterInfo()] == [
        (name, entry.get("displayname"), entry.get("type")) for name, entry in shown.items()]
    assert all(len(entry.findtext("dialogReference")) > 30 for entry in shown.values())
    assert root.findtext("tool/summary") and root.findtext("tool/usage") and root.find("tool").get("name") == name


def test_shared_defaults_cannot_tick_a_field(session):
    rename_alias(session, "Batch")
    ticket = session.toolbox._proposals([session.table], {})["Sites", "kind"]["ticket"]
    session.answers.parent.mkdir()
    (session.answers.parent / "defaults.json").write_text(json.dumps({"fields": {}, "shown_values": {"Sites/kind": ticket}}))
    session.run()
    session.tool.updateParameters(session.ps)
    assert session.params["shown_values"].values == [["Sites", "kind", "Batch (String)", False]]
    assert "Open" not in session.profile.read_text(encoding="utf-8")


@pytest.mark.parametrize("meaning", ["Name of the owner", "Name of the reporter", "Volunteer who planted the tree"])
def test_a_field_flagged_as_personal_cannot_be_ticked(session, meaning):
    rename_alias(session, "Batch")
    session.params["shown_values"].values = [["Sites", "kind", "Batch (String)", True]]
    session.params["fields"].values = [["Sites", "kind", meaning]]
    session.run()
    assert "shown_values" not in json.loads(session.answers.read_bytes())
    assert "Open" not in session.profile.read_text(encoding="utf-8") + session.table.metadata.description
    session.tool.updateParameters(session.ps)
    assert not session.params["shown_values"].values


@pytest.mark.parametrize("ticks", [[], {"Sites/kind": True}, {"Sites/kind": "yes"}, {"x@example.invalid/kind": "0" * 16}])
def test_broken_ticks_are_refused(session, ticks):
    session.answers.parent.mkdir()
    session.answers.write_text(json.dumps({"format": 1, "fields": {}, "shown_values": ticks}))
    with pytest.raises(session.toolbox._Problem):
        session.toolbox._load(session.answers)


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


@pytest.fixture
def standard(session, tmp_path):
    path = tmp_path / "private folder" / "sites.csv"
    path.parent.mkdir()
    path.write_text("kind,mobile\nOpen,\n")
    session.params["standard_files"].value = True
    session.params["dataset_page"].value = "https://example.org/sites"
    session.params["published"].value = "2026-02-07"
    session.params["downloads"].values = [["Sites", "https://example.org/sites.csv", str(path)]]
    session.dcat = session.answers.parent / "Survey.dcat-ap.jsonld"
    session.croissant = session.answers.parent / "Survey.croissant.jsonld"
    return session


def test_unticked_box_changes_nothing(session):
    session.run()
    before = session.answers.read_bytes(), session.profile.read_bytes()
    assert "standard_files" not in json.loads(before[0]) and "downloads" not in json.loads(before[0])
    assert sorted(path.name for path in session.answers.parent.iterdir()) == ["Survey.json", "Survey.profile.json"]
    assert "Croissant" not in repr(session.log)


def test_standard_files_beside_the_pair(standard, tmp_path):
    standard.run()
    record = json.loads(standard.croissant.read_bytes())
    assert record["distribution"][0]["contentUrl"] == "https://example.org/sites.csv"
    assert json.loads(standard.dcat.read_bytes())["@graph"][2]["dcat:distribution"]
    outputs = [file.read_text(encoding="utf-8") for file in (standard.answers, standard.profile, standard.dcat, standard.croissant)]
    assert "private folder" not in repr((outputs, standard.log)) and "not for disclosure" not in repr(outputs)
    answers = json.loads(outputs[0])
    assert answers["downloads"] == {"Sites": "https://example.org/sites.csv"} and answers["standard_files"] is True
    standard.tool.updateParameters(standard.ps)
    assert standard.params["standard_files"].value is True and standard.params["published"].value == "2026-02-07"
    assert standard.params["downloads"].values == [["Sites", "https://example.org/sites.csv", ""]]


def test_incomplete_croissant_is_removed_and_explained(standard):
    standard.run()
    standard.params["published"].value = None
    standard.params["downloads"].values = [["Sites", "https://example.org/sites.csv", ""]]
    standard.log.clear()
    standard.run()
    assert standard.dcat.exists() and not standard.croissant.exists()
    message = next(line for line in standard.log if "Croissant" in line)
    assert "Publication date" in message and "File on this computer for Sites" in message
    standard.params["standard_files"].value = False
    standard.log.clear()
    standard.run()
    assert "not updated" in repr(standard.log) and standard.dcat.exists()


def test_only_its_own_files_are_replaced(standard):
    standard.answers.parent.mkdir(exist_ok=True)
    standard.croissant.write_text("{}")
    with pytest.raises(RuntimeError, match="did not write"):
        standard.run()
    assert standard.croissant.read_text() == "{}" and not standard.answers.exists()


@pytest.mark.parametrize("ending", [".json", ".profile.json", ".dcat-ap.jsonld", ".croissant.jsonld"])
def test_an_output_is_no_download(standard, ending):
    standard.run()
    chosen = standard.answers.parent / ("Survey" + ending)
    before = chosen.read_bytes()
    standard.params["downloads"].values = [["Sites", "https://example.org/x", str(chosen)]]
    with pytest.raises(RuntimeError, match="not a file that this tool writes"):
        standard.run()
    assert chosen.read_bytes() == before


def test_unticked_box_ignores_other_files(session):
    session.answers.parent.mkdir(exist_ok=True)
    (session.answers.parent / "survey.croissant.jsonld").write_text("{}")
    (session.answers.parent / "Survey.dcat-ap.jsonld").write_text("{}")
    session.run()
    assert session.answers.exists() and "Croissant" not in repr(session.log)


PRIVATE_PARTS = [
    "nora@example.org", "nora%40example.org", "nora%29@example.org", "nora%2540example.org", "t%3Bsig%3Dabc", "%30501112223",
    "+447911123456", "%2B447911123456", "+33+6+12+34+56+78", "%2B33%2B6%2B12%2B34%2B56%2B78", "050+123+4567", "Bearer eyJhbGciOi.J9.abc", "Bearer%20eyJhbGciOi", "Basic%20bm9yYTpwYXNz", "Basic QWxhZGRpbg==",
    "%2525252525252541"]


@pytest.mark.parametrize("part", PRIVATE_PARTS)
def test_private_file_names_are_refused(standard, tmp_path, part):
    (tmp_path / (part + ".csv")).write_text("kind\nOpen\n")
    standard.params["downloads"].values = [["Sites", "https://example.org/sites.csv", str(tmp_path / (part + ".csv"))]]
    with pytest.raises(RuntimeError, match="Rename the download file"):
        standard.run()


@pytest.mark.parametrize("address", [
    *(start + part for start in ("u/", "?a=", "t.csv#a=", "t.csv?a=b#c=") for part in PRIVATE_PARTS),
    "?phone=050+123+4567", "?tel=+44%207911%20123456", "?u=https%3A%2F%2Fb.example%2Ft.csv%3FX-Amz-Signature%3Dabc",
    "?u=postgres://reader:p%23ss@dbhost/trees", "?u=https%3A%2F%2Freader%3Ap%2523w%40db%2Fx", "?t%256Fken%253Dabc"])
def test_private_addresses_are_refused(session, address):
    for key in ("dataset_page", "download"):
        with pytest.raises(session.toolbox._Problem):
            session.toolbox._text("https://example.org/" + address, key)


@pytest.mark.parametrize("address", [
    "City%20Trees%2020260207.csv", "Trees%202026-02-07.csv", "Basic%20Services.csv", "Basic%20map/t.csv",
    "?title=Basic+Services", "Trees+2026+02+07.csv", "?layers=1+2+3", "2026+02+07+10+30.csv", "10+20+30+40+50.csv", "?time=2026-02-07T10:00:00+03:00", "%D8%B4%D8%AC%D8%B1%2020260207", "100%25/a%zz"])
def test_ordinary_encoded_addresses_are_accepted(standard, address):
    standard.params["dataset_page"].value = "https://example.org/" + address
    standard.params["downloads"].values = [["Sites", "https://example.org/" + address, ""]]
    standard.run()
    assert json.loads(standard.answers.read_bytes())["downloads"] == {"Sites": "https://example.org/" + address}


def test_an_older_source_address_still_loads(session):
    session.params["source_url"].value = "https://example.org:port/x"
    session.run()
    session.tool.updateParameters(session.ps)
    session.run()
    assert session.params["source_url"].value == "https://example.org:port/x"


def test_a_layer_has_one_download_row(standard):
    standard.params["downloads"].values = [["Sites", "https://example.org/a.csv", ""], ["Sites", "", ""]]
    with pytest.raises(RuntimeError, match="once each"):
        standard.run()


def test_unticked_box_ignores_an_old_download_row(session):
    session.params["downloads"].values = [["Gone", "https://example.org/a.csv", ""]]
    session.run()
    assert "downloads" not in json.loads(session.answers.read_bytes())


def test_an_own_file_with_a_byte_order_mark_is_replaced(standard):
    standard.run()
    before = standard.croissant.read_bytes()
    standard.croissant.write_bytes(b"\xef\xbb\xbf" + before)
    standard.run()
    assert standard.croissant.read_bytes() == before


def test_plain_version_number_in_defaults(session):
    session.toolbox.ORG_DEFAULTS.write_text('{"version": 2, "owner": "Area"}')
    session.tool.updateParameters(session.ps)
    assert session.params["owner"].value == "Area" and session.params["version"].value == "2"


@pytest.mark.parametrize("remove", [False, True])
def test_failed_run_restores_all_four_files(standard, monkeypatch, remove):
    standard.run()
    files = standard.answers, standard.profile, standard.dcat, standard.croissant
    before = [file.read_bytes() for file in files]
    standard.params["title_en"].value = "Updated"
    if remove:
        standard.params["published"].value = None
    def fail(*args):
        assert standard.croissant.exists() is not remove
        raise RuntimeError("Private test marker")
    monkeypatch.setattr(standard.toolbox, "write_metadata", fail)
    with pytest.raises(RuntimeError):
        standard.run()
    assert [file.read_bytes() for file in files] == before
    assert not list(standard.answers.parent.glob(".metadata_*"))


@pytest.mark.parametrize("key,value", [
    ("published", "07/02/2026"), ("published", "20260207"), ("dataset_page", "file:///c:/x"), ("dataset_page", "http://[::1"), ("dataset_page", "https://a b.org"),
    ("dataset_page", "https://a.org:x/"), ("dataset_page", "https://m\u00fcnchen.example/"),
    ("dataset_page", "https://a<b.org/"), ("dataset_page", "https://a\tb.org/"),
    *(entry for hidden in ("u/nora%40example.org/t.csv", "?u=https%3A%2F%2Fb.example%2Ft.csv%3FX-Amz-Signature%3Dabc",
                           "?t%256Fken%253Dabc", "?phone=050+123+4567", "?a=Bearer%20abc", "%2525252525252541")
      for entry in (("dataset_page", "https://example.org/" + hidden),
                    ("downloads", [["Sites", "https://example.org/" + hidden, ""]]))),
    ("dataset_page", "https://example.org/?token=marker"),
    ("downloads", [["Other", "https://example.org/x.csv", ""]]), ("downloads", [["Sites", "sites.csv", ""]]),
    ("downloads", [["Sites", "https://example.org/x.csv?sig=marker", ""]]),
    ("downloads", [["Sites", "https://example.org/x.csv", "/no/such/marker.csv"]]),
])
def test_invalid_standard_entries_write_nothing(standard, key, value):
    setattr(standard.params[key], "values" if key == "downloads" else "value", value)
    with pytest.raises(RuntimeError, match="Metadata not changed"):
        standard.run()
    assert not standard.answers.exists() and not vars(standard.m.metadata) and "marker" not in repr(standard.log)


@pytest.mark.parametrize("bad", ['{"downloads":[]}', '{"downloads":{"Sites":1}}', '{"standard_files":"yes"}', '{"published":"soon"}'])
def test_invalid_saved_standard_entries_are_kept(session, bad):
    session.answers.parent.mkdir()
    session.answers.write_text(bad)
    session.tool.updateParameters(session.ps)
    assert not session.params["owner"].value and session.answers.read_text() == bad


@pytest.mark.parametrize("checked", [False, True])
def test_the_row_number_is_named_when_no_field_is_a_key(session, checked):
    session.params["rule_checks"].value = checked
    fields = [Obj(name=name, aliasName=name, type=kind, domain="") for name, kind in (
        ("FID", "OID"), ("kind", "String"), ("mobile", "String"))]
    session.arcpy.Describe = lambda _: Obj(fields=fields)
    session.run()
    text = session.table.metadata.description
    assert "No field was recognized as the identifier of a record. It may need more than one field. The row number FID identifies a record only in this source" in text
    assert "global ID" not in text and "_system" not in session.profile.read_text(encoding="utf-8")


@pytest.fixture
def ruled(session):
    """One of two records holds a code that the domain of the field does not list."""
    domain = Obj(name="Kind", domainType="CodedValue", codedValues={"Open": "Open"})
    fields = [Obj(name=k, aliasName=k, type="String", domain="Kind" if k == "kind" else "") for k in ("kind", "mobile")]
    session.arcpy.Describe = lambda _: Obj(fields=fields, path="inventory.gdb")
    session.arcpy.da.ListDomains = lambda _: [domain]
    first = session.arcpy.da.SearchCursor

    def cursor(item, headings):
        if headings[0] != "OID@":
            return first(item, headings)
        assert item.selection is None and not item.removed and headings == ["OID@", "kind"]
        return contextlib.nullcontext(iter([(7, "Open"), (8, "Closed")]))

    session.arcpy.da.SearchCursor = cursor
    session.params["rule_checks"].value = True
    session.list = session.answers.parent / "Survey.checks.csv"
    return session


def test_a_personal_object_id_is_never_written(ruled):
    fields = [Obj(name="national_id", aliasName="national_id", type="OID"), *ruled.arcpy.Describe(None).fields]
    ruled.arcpy.Describe = lambda _: Obj(fields=fields, path="inventory.gdb")
    first = ruled.arcpy.da.SearchCursor
    ruled.arcpy.da.SearchCursor = lambda item, headings: (
        contextlib.nullcontext(iter([("Open",), ("Closed",)])) if headings == ["kind"] else first(item, headings))
    ruled.run()
    assert ruled.list.read_bytes() == b"\xef\xbb\xbflayer,object_id,field,broken_rule\r\n"
    layer, = json.loads(ruled.profile.read_bytes())["layers"]
    assert layer["rule_checks"] == [{"field": "kind", "rule": "code", "records": 1, "listed": 0}]
    assert "layers whose record number is missing or personal" in repr(ruled.log)


def test_records_that_break_a_rule_are_listed(ruled):
    ruled.run()
    assert ruled.list.read_bytes() == (b"\xef\xbb\xbflayer,object_id,field,broken_rule\r\n"
                                       b"Sites,8,kind,Code not in the domain\r\n")
    layer, = json.loads(ruled.profile.read_bytes())["layers"]
    assert layer["rule_checks"] == [{"field": "kind", "rule": "code", "records": 1, "listed": 1}]
    assert "Values that break a domain, a subtype or the order of two dates: 1." in repr(ruled.log) and ruled.selection == {2}
    assert "kind: 1 record with a code" in ruled.table.metadata.description
    assert "rule_checks" not in json.loads(ruled.answers.read_bytes())
    before = ruled.list.read_bytes(), ruled.profile.read_bytes()
    ruled.run()
    assert (ruled.list.read_bytes(), ruled.profile.read_bytes()) == before


def test_without_the_box_no_list_is_written(ruled):
    ruled.params["rule_checks"].value = False
    ruled.run()
    assert not ruled.list.exists() and "rule_checks" not in ruled.profile.read_text()
    assert "kind: 1 record with a code" in ruled.table.metadata.description
    ruled.params["rule_checks"].value = True
    ruled.run()
    ruled.params["rule_checks"].value = False
    ruled.log.clear()
    ruled.run()
    assert ruled.list.exists() and "was not updated" in repr(ruled.log)


def test_a_list_of_another_origin_is_kept(ruled):
    ruled.answers.parent.mkdir()
    ruled.list.write_text("my,own,list\n")
    with pytest.raises(RuntimeError, match="did not write"):
        ruled.run()
    assert ruled.list.read_text() == "my,own,list\n" and not ruled.answers.exists()


@pytest.mark.parametrize("both", [False, True])
def test_a_failure_restores_the_list(ruled, monkeypatch, both):
    ruled.params["standard_files"].value = both
    ruled.run()
    files = sorted(ruled.answers.parent.iterdir())
    before = [file.read_bytes() for file in files]
    assert len(files) == (4 if both else 3)
    ruled.params["title_en"].value = "Updated"
    monkeypatch.setattr(ruled.toolbox, "write_metadata", lambda *args: 1 / 0)
    with pytest.raises(RuntimeError):
        ruled.run()
    assert sorted(ruled.answers.parent.iterdir()) == files and [file.read_bytes() for file in files] == before


def test_a_failed_check_is_reported(ruled):
    first = ruled.arcpy.da.SearchCursor

    def cursor(item, headings):
        if headings[0] == "OID@":
            raise RuntimeError("private diagnostic")
        return first(item, headings)

    ruled.arcpy.da.SearchCursor = cursor
    ruled.run()
    assert "Some rules were not checked in Sites" in repr(ruled.log) and "No record breaks" not in repr(ruled.log)
    assert "private diagnostic" not in repr(ruled.log) + ruled.profile.read_text()


def test_a_rule_of_a_personal_field_is_not_denied(ruled):
    ruled.params["fields"].values = [["Sites", "kind", "Owner name"]]
    ruled.run()
    assert "personal fields that were not checked: 1" in repr(ruled.log)
    assert "found no rule" not in repr(ruled.log) and "No record breaks" not in repr(ruled.log)


def test_a_default_for_the_bare_name_protects_a_field_with_its_table_before_it(session):
    full = "smt.Sites.AREA"
    fields = [Obj(name=name, aliasName=name, type="String", domain="") for name in ("kind", full)]
    session.arcpy.Describe = lambda _: Obj(fields=fields, catalogPath="C:/x/dev.sde\\smt.Sites")
    session.arcpy.da.SearchCursor = lambda *_: contextlib.nullcontext(iter([("Open", "Quillon Vexley")]))
    session.answers.parent.mkdir()
    (session.answers.parent / "defaults.json").write_text(json.dumps({"fields": {"AREA": {"meaning_en": "Name of the owner"}}}))
    typed = {key: item.value for key, item in session.params.items() if item.value}
    session.tool.updateParameters(session.ps)
    for key, value in typed.items():
        session.params[key].value = value
    session.run()
    field = json.loads(session.profile.read_bytes())["layers"][0]["fields"][1]
    assert field["name"] == full and field["personal"]
    assert "Vexley" not in session.profile.read_text() + repr((vars(session.table.metadata), session.log))


SECRET = "invented-secret-0123456789"


@pytest.fixture
def asked(session, monkeypatch):
    """The second tool on the map of the session, with a service that answers from a list."""
    tool = session.toolbox.SuggestMeanings()
    ps = tool.getParameterInfo()
    lookup = {p.name: p for p in ps}
    for key, value in {"map": "Survey", "address": "https://example.com/v1", "model": "invented-1", "token": SECRET}.items():
        lookup[key].value = value
    sent = []

    def ask(url, model, token, content, checkpoint):
        sent.append((url, model, token, content))
        return service.answer
    monkeypatch.setattr(session.toolbox.ai, "ask", ask)
    log = []
    channel = Obj(**{key: log.append for key in ("addMessage", "addWarningMessage", "addErrorMessage")})
    service = Obj(params=lookup, sent=sent, log=log, run=lambda: tool.execute(ps, channel), answer='{"1": "State of the gate"}',
                  file=session.answers.with_suffix(".suggestions"), tool=tool, ps=ps)
    return service


def test_the_first_run_shows_the_exact_list_and_sends_nothing(session, asked):
    asked.params["send"].value = True
    asked.run()
    assert not asked.sent and "Nothing was sent" in asked.log[1]
    asked.run()
    (url, model, token, content), = asked.sent
    assert (url, model, token) == ("https://example.com/v1/chat/completions", "invented-1", SECRET)
    assert content in asked.log and json.loads(content) == {
        "table": "Sites", "fields": [{"id": "1", "name": "kind", "alias": "", "type": "String"}]}
    everything = repr(asked.log) + "".join(f.read_text(encoding="utf-8") for f in asked.file.parent.iterdir())
    assert SECRET not in everything and "example.com" not in everything
    assert not vars(session.m.metadata) and session.selection == {2}


@pytest.mark.parametrize("change", ["address", "model", "layer_names", "alias"])
def test_the_tick_counts_only_for_the_list_that_was_shown(session, asked, change):
    asked.run()
    asked.params["send"].value = True
    if change == "alias":
        rename_alias(session, "Batch")
    else:
        asked.params[change].value = {"address": "https://example.org/v1", "model": "invented-2", "layer_names": False}[change]
    asked.run()
    assert not asked.sent and "not the one that you saw" in repr(asked.log)
    asked.run()
    assert len(asked.sent) == 1


def suggest(asked):
    asked.params["send"].value = True
    asked.run()
    asked.run()


def test_a_suggestion_is_used_only_after_a_tick_and_keeps_its_origin(session, asked):
    rename_alias(session, "Batch")
    suggest(asked)
    session.tool.updateParameters(session.ps)
    assert session.params["ai_suggestions"].values == [["Sites", "kind", "State of the gate", False]]
    restore(session)
    session.run()
    assert "State of the gate" not in session.answers.read_text() + session.profile.read_text() + session.table.metadata.description
    session.params["ai_suggestions"].values = [["Sites", "kind", "State of the gate", True]]
    for _ in range(2):
        # The second run is from a form that was not refreshed.
        session.run()
        assert json.loads(session.answers.read_bytes())["fields"]["Sites/kind"]["meaning_en"] == "State of the gate"
    session.tool.updateParameters(session.ps)
    assert not session.params["ai_suggestions"].values and session.params["fields"].values[0][2] == "State of the gate"
    restore(session)
    session.run()
    meaning = json.loads(session.profile.read_bytes())["layers"][0]["fields"][0]["meaning"]
    assert meaning["text"] == "State of the gate" and meaning["basis"] == session.toolbox.exposure.AI_BASIS
    assert "suggested by an AI model and accepted by the author" in session.table.metadata.description
    # What the author accepted is not asked about again.
    asked.log.clear()
    with pytest.raises(RuntimeError, match="No field is left"):
        asked.run()


def restore(session):
    for key, value in {"owner": "Asset office", "purpose_en": "Document inspections.", "title_en": "Inspection sites",
                       "classification": "Public", "update_frequency": "Monthly", "topic_category": "location", "licence_id": "CC0-1.0"}.items():
        session.params[key].value = value


def test_an_accepted_suggestion_cannot_open_the_values(session, asked):
    rename_alias(session, "Batch")
    asked.answer = '{"1": "Building type"}'
    suggest(asked)
    session.params["ai_suggestions"].values = [["Sites", "kind", "Building type", True]]
    session.run()
    assert "Open" not in session.profile.read_text() + session.table.metadata.description
    # The origin must not depend on the file of suggestions or on the alias.
    for change in (asked.file.unlink, lambda: rename_alias(session, "Kind code")):
        change()
        session.tool.updateParameters(session.ps)
        restore(session)
        session.run()
        assert "Open" not in session.profile.read_text() + session.table.metadata.description
        assert "accepted by the author" in session.profile.read_text()
    session.params["fields"].values = [["Sites", "kind", "Phase of the work"]]
    session.run()
    assert '"ai_meanings"' not in session.answers.read_text()


def test_a_meaning_typed_by_the_author_is_the_authors_own(session, asked):
    suggest(asked)
    session.tool.updateParameters(session.ps)
    restore(session)
    session.params["fields"].values = [["Sites", "kind", "State of the gate"]]
    for _ in range(2):
        session.run()
        assert origin(session)["basis"] == "author"
        session.tool.updateParameters(session.ps)
        restore(session)


@pytest.mark.parametrize("content", ['["suggestions"]', '"my suggestions"', '{"suggestions": {"note": "one"}}'])
def test_a_file_of_someone_else_is_not_replaced(session, asked, content):
    asked.file.parent.mkdir()
    asked.file.write_text(content)
    with pytest.raises(RuntimeError, match="this tool did not write it"):
        asked.run()
    assert asked.file.read_text() == content


def test_a_field_that_the_last_run_flagged_from_its_values_is_not_sent(session, asked):
    session.run()
    record = json.loads(session.profile.read_bytes())
    record["layers"][0]["fields"][0]["personal"] = True
    session.profile.write_text(json.dumps(record))
    with pytest.raises(RuntimeError, match="No field is left"):
        asked.run()


def test_a_suggestion_about_a_person_hides_the_field(session, asked):
    asked.answer = '{"1": "Name of the site owner"}'
    suggest(asked)
    session.params["ai_suggestions"].values = [["Sites", "kind", "Name of the site owner", True]]
    session.run()
    assert json.loads(session.profile.read_bytes())["layers"][0]["fields"][0]["personal"]


def test_the_meaning_of_the_author_wins(session, asked):
    suggest(asked)
    session.params["fields"].values = [["Sites", "kind", "Phase of the work"]]
    session.params["ai_suggestions"].values = [["Sites", "kind", "State of the gate", True]]
    session.run()
    assert json.loads(session.answers.read_bytes())["fields"]["Sites/kind"]["meaning_en"] == "Phase of the work"


@pytest.mark.parametrize("case", ["alias", "text"])
def test_a_suggestion_that_no_longer_fits_stops_the_run(session, asked, case):
    suggest(asked)
    session.params["ai_suggestions"].values = [["Sites", "kind", "State of the gate" if case == "alias" else "Another text", True]]
    if case == "alias":
        rename_alias(session, "Batch")
    with pytest.raises(RuntimeError, match="no longer fits"):
        session.run()
    assert not session.answers.exists()


@pytest.mark.parametrize("case", ["answer", "cancel", "foreign file", "token", "address"])
def test_a_failed_run_changes_no_file(session, asked, case):
    suggest(asked)
    before = asked.file.read_bytes()
    asked.answer = '{"1": "Another meaning of it"}'
    if case == "answer":
        asked.answer = "I cannot help with " + SECRET
    elif case == "foreign file":
        before = b"my notes"
        asked.file.write_bytes(before)
    elif case == "token":
        asked.params["token"].value = SECRET + "\nX: 1"
    elif case == "address":
        asked.params["address"].value = "http://example.com/v1"
    if case == "cancel":
        session.toolbox.ai.ask = lambda *args: setattr(session.arcpy.env, "isCancelled", True) or args[-1]()
        asked.run()
    else:
        with pytest.raises(RuntimeError, match="No suggestion was saved"):
            asked.run()
    assert asked.file.read_bytes() == before and SECRET not in repr(asked.log)
    assert [f.name for f in asked.file.parent.iterdir()] == [asked.file.name]


def test_shared_and_personal_meanings_are_not_sent(session, asked):
    session.toolbox.ORG_DEFAULTS.write_text(json.dumps({"fields": {"kind": {"meaning_en": "Phase of the work"}}}))
    with pytest.raises(RuntimeError, match="No field is left"):
        asked.run()


def test_the_first_tool_never_loads_the_network(session, asked, monkeypatch):
    suggest(asked)
    monkeypatch.setattr(session.toolbox.ai, "_post", lambda *_: pytest.fail("contacted a service"))
    monkeypatch.setattr(session.toolbox.ai, "ask", lambda *_: pytest.fail("contacted a service"))
    session.tool.updateParameters(session.ps)
    restore(session)
    session.run()


def accept(session, asked):
    suggest(asked)
    session.params["ai_suggestions"].values = [["Sites", "kind", "State of the gate", True]]
    session.run()
    session.tool.updateParameters(session.ps)
    restore(session)


def origin(session):
    return json.loads(session.profile.read_bytes())["layers"][0]["fields"][0]["meaning"]


def test_an_accepted_suggestion_cannot_hide_that_a_table_is_about_people():
    """The rules read the nationality in the alias. A model that calls it a category must not open the fields beside it."""
    from metadata_author import mdgen

    def values(text):
        fields = [{"name": "c1", "alias": "\u0627\u0644\u062c\u0646\u0633\u064a\u0629", "type": "String", "personal": False, "filled": 3, "values": [("x", 3)]},
                  {"name": "building_type", "alias": "building_type", "type": "String", "personal": False, "filled": 3, "values": [("Shop", 2), ("House", 1)]}]
        layer = {"name": "Sites", "fields": fields, "count": 3}
        answers = {"fields": {"Sites/c1": {"meaning_en": text}}, "ai_meanings": {"Sites/c1": text}} if text else {}
        mdgen.suggest_fields([layer], {}, answers=answers)
        return fields[1].get("values")
    assert not values("") and not values("Category of the record")


def test_a_shared_default_with_the_same_text_does_not_lose_what_was_accepted(session, asked):
    accept(session, asked)
    session.toolbox.ORG_DEFAULTS.write_text(json.dumps({"fields": {"kind": {"meaning_en": "State of the gate"}}}))
    session.tool.updateParameters(session.ps)
    restore(session)
    session.run()
    assert origin(session) == {"text": "State of the gate", "unit": "", "basis": session.toolbox.exposure.AI_BASIS}


@pytest.mark.parametrize("typed", ["", "State of the gate"])
@pytest.mark.parametrize("text", ["Phase of the work", "State of the gate"])
def test_an_old_form_cannot_replace_a_newer_meaning_of_the_author(session, asked, text, typed):
    suggest(asked)
    session.params["ai_suggestions"].values = [["Sites", "kind", "State of the gate", True]]
    session.params["fields"].values = [["Sites", "kind", typed]]
    session.answers.write_text(json.dumps({"fields": {"Sites/kind": {"meaning_en": text}}}))
    before = session.answers.read_bytes()
    with pytest.raises(RuntimeError, match="newer meaning"):
        session.run()
    assert session.answers.read_bytes() == before


@pytest.mark.parametrize("loss", ["answers deleted", "explained elsewhere", "other alias"])
def test_an_old_form_cannot_turn_an_accepted_text_into_one_by_the_author(session, asked, loss):
    rename_alias(session, "Batch")
    asked.answer = '{"1": "Building type"}'
    suggest(asked)
    session.params["ai_suggestions"].values = [["Sites", "kind", "Building type", True]]
    session.run()
    session.tool.updateParameters(session.ps)
    restore(session)
    session.params["opened"].value = None  # a run without the state of the form
    assert not session.params["ai_suggestions"].values and session.params["fields"].values[0][2] == "Building type"
    session.answers.unlink()
    if loss == "other alias":
        rename_alias(session, "BATCH")
    if loss == "explained elsewhere":
        (session.answers.parent / "defaults.json").write_text('{"fields": {"kind": {"meaning_en": "Phase of the work"}}}')
    session.run()
    assert origin(session)["basis"] == session.toolbox.exposure.AI_BASIS
    assert "Open" not in session.profile.read_text() + session.table.metadata.description


def test_an_old_form_cannot_put_an_accepted_text_over_a_newer_one_by_the_author(session, asked):
    accept(session, asked)
    session.params["opened"].value = None  # a run without the state of the form
    doc = json.loads(session.answers.read_bytes())
    del doc["ai_meanings"]
    doc["fields"]["Sites/kind"]["meaning_en"] = "Phase of the work"
    session.answers.write_text(json.dumps(doc))
    before = session.answers.read_bytes()
    with pytest.raises(RuntimeError, match="clear that meaning, run, and tick"):
        session.run()
    assert session.answers.read_bytes() == before
    # The way that the message names works.
    for column, rows in (("fields", [["Sites", "kind", ""]]), ("ai_suggestions", [["Sites", "kind", "State of the gate", True]])):
        session.tool.updateParameters(session.ps)
        restore(session)
        if column == "ai_suggestions":
            assert session.params[column].values == [[*rows[0][:3], False]]
        session.params[column].values = rows
        session.run()
    assert origin(session)["basis"] == session.toolbox.exposure.AI_BASIS


def test_an_accepted_text_keeps_its_origin_when_the_model_suggests_another(session, asked):
    accept(session, asked)
    asked.file.write_text(asked.file.read_text().replace("State of the gate", "Kind of the gate"))
    for _ in range(2):
        session.run()
        assert origin(session)["basis"] == session.toolbox.exposure.AI_BASIS
        session.tool.updateParameters(session.ps)
        restore(session)


@pytest.mark.parametrize("answer", ['{"1": "Kind of the gate"}', '{"1": ""}'])
def test_an_old_form_keeps_the_origin_of_words_that_a_later_answer_replaced(session, asked, answer):
    accept(session, asked)
    session.params["opened"].value = None  # a run without the state of the form
    doc = json.loads(session.answers.read_bytes())
    del doc["ai_meanings"], doc["fields"]["Sites/kind"]
    session.answers.write_text(json.dumps(doc))
    asked.answer = answer
    for _ in range(2):
        asked.run()
    assert "State of the gate" not in str(json.loads(asked.file.read_bytes())["suggestions"])
    session.run()
    assert origin(session)["basis"] == session.toolbox.exposure.AI_BASIS


@pytest.mark.parametrize("change", ["newer meaning", "first answers", "deleted"])
def test_an_old_form_cannot_replace_newer_answers(session, change):
    if change != "first answers":
        session.run()
    session.tool.updateParameters(session.ps)
    restore(session)
    session.params["fields"].values = [["Sites", "kind", "State of the gate"]]
    session.run()
    session.run()  # Its own answers do not stop a form.
    if change == "first answers":
        session.answers.unlink()
        session.tool.updateParameters(session.ps)
        restore(session)
    if change == "deleted":
        session.answers.unlink()
    else:
        session.answers.write_text('{"fields": {"Sites/kind": {"meaning_en": "Phase of the work"}}}')
    before = session.answers.read_bytes() if session.answers.exists() else None
    with pytest.raises(RuntimeError, match="open the tool again"):
        session.run()
    assert (session.answers.read_bytes() if session.answers.exists() else None) == before
    session.tool.updateParameters(session.ps)
    restore(session)
    session.run()
    assert change == "deleted" or "Phase of the work" in session.answers.read_text()


NEWER = '{"fields": {"Sites/kind": {"meaning_en": "Phase of the work"}}}'


def test_one_of_two_forms_cannot_replace_what_the_other_saved(session):
    session.run()
    forms = []
    for text in ("First text", "Second text"):
        form = session.tool.getParameterInfo()
        form[1].value, form[1].altered = "Survey", True
        session.tool.updateParameters(form)
        params = {p.name: p for p in form}
        params["fields"].values = [["Sites", "kind", text]]
        forms.append(form)
    channel = Obj(**dict.fromkeys(("addMessage", "addWarningMessage", "addErrorMessage"), session.log.append))
    session.tool.execute(forms[0], channel)
    session.tool.execute(forms[0], channel)
    with pytest.raises(RuntimeError, match="open the tool again"):
        session.tool.execute(forms[1], channel)
    assert "First text" in session.answers.read_text()


def test_the_state_of_the_form_reaches_a_run_in_another_process(session, monkeypatch):
    session.run()
    session.tool.updateParameters(session.ps)
    restore(session)
    session.answers.write_text(NEWER)
    other = new_tool(monkeypatch, session.arcpy)
    channel = Obj(**dict.fromkeys(("addMessage", "addWarningMessage", "addErrorMessage"), session.log.append))
    with pytest.raises(RuntimeError, match="open the tool again"):
        other.SuggestMetadata().execute(session.ps, channel)
    assert session.answers.read_text() == NEWER


def test_answers_that_change_while_the_data_is_read_stay(session, monkeypatch):
    session.tool.updateParameters(session.ps)
    restore(session)
    read = session.toolbox.readers.profile_layers

    def slow(*args, **kwargs):
        session.answers.parent.mkdir(exist_ok=True)
        session.answers.write_text(NEWER)
        return read(*args, **kwargs)

    monkeypatch.setattr(session.toolbox.readers, "profile_layers", slow)
    with pytest.raises(RuntimeError, match="open the tool again"):
        session.run()
    assert session.answers.read_text() == NEWER and not session.profile.exists() and not vars(session.m.metadata)


def test_a_row_for_another_suggestion_does_not_make_the_words_of_a_model_the_authors(session, asked):
    suggest(asked)
    session.tool.updateParameters(session.ps)
    restore(session)
    asked.answer = '{"1": "Kind of the gate"}'
    for _ in range(2):
        asked.run()
    session.params["fields"].values = [["Sites", "kind", "Kind of the gate"]]
    session.run()
    assert origin(session)["basis"] == session.toolbox.exposure.AI_BASIS


def test_cancelling_the_list_saves_nothing(session, asked, monkeypatch):
    digest = session.toolbox.ai.digest
    monkeypatch.setattr(session.toolbox.ai, "digest", lambda *args: setattr(session.arcpy.env, "isCancelled", True) or digest(*args))
    asked.run()
    assert "Cancelled" in repr(asked.log) and not asked.file.exists()


def test_a_text_by_the_author_stays_so_when_a_model_suggests_the_same(session, asked):
    suggest(asked)
    suggestions = asked.file.read_bytes()
    asked.file.unlink()
    session.params["fields"].values = [["Sites", "kind", "State of the gate"]]
    session.run()
    asked.file.write_bytes(suggestions)
    session.run()
    assert origin(session)["basis"] == "author" and "ai_meanings" not in session.answers.read_text()


@pytest.mark.parametrize("name", ["defaults.json", "Other.json"])
def test_an_old_form_cannot_replace_a_newer_meaning_from_elsewhere(session, asked, name):
    suggest(asked)
    session.params["ai_suggestions"].values = [["Sites", "kind", "State of the gate", True]]
    field = "kind" if name == "defaults.json" else "Roads/kind"
    (session.answers.parent / name).write_text(json.dumps({"fields": {field: {"meaning_en": "Phase of the work"}}}))
    with pytest.raises(RuntimeError, match="no longer fits"):
        session.run()
    assert not session.answers.exists()


def test_an_accepted_suggestion_is_not_taken_into_another_map(session, asked):
    accept(session, asked)
    session.answers.rename(session.answers.with_name("Other.json"))
    _, glossary = session.toolbox._load(session.answers)
    assert "kind" not in glossary


@pytest.mark.parametrize("content", ["", "{", '{"layers": [1]}'])
def test_a_damaged_profile_stops_the_list(session, asked, content):
    session.run()
    session.profile.write_text(content)
    with pytest.raises(RuntimeError, match="profile cannot be read"):
        asked.run()
    assert not asked.file.exists()


def test_suggestions_of_a_map_that_differs_in_capitals_are_not_used(session, asked):
    suggest(asked)
    asked.file.rename(asked.file.with_name("SURVEY.suggestions"))
    for run in (session.run, asked.run):
        with pytest.raises(RuntimeError, match="only in capitalization"):
            run()
    assert [f.name for f in asked.file.parent.iterdir()] == ["SURVEY.suggestions"]
