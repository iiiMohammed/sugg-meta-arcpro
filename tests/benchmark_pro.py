# SPDX-License-Identifier: Apache-2.0
"""Compare two clean checkouts under one licensed, isolated performance job.

propy.bat tests/benchmark_pro.py --baseline ../baseline --output ../benchmark.jsonl
Append --sizes 100 200 --trials 1 for a diagnostic run. The second fixture
(200 or 200,000) is square polygons. Points keep the other scales comparable.
Each size has a full warmup round. Timings exclude setup, result validation and
cleanup. Memory is sampled working set of the shared Pro Python process only,
including retained caches. It excludes child processes and can miss short peaks.
"""
import argparse
import ctypes
import hashlib
import importlib.machinery
import importlib.util
import json
import shutil
import statistics
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from pathlib import Path
from types import SimpleNamespace

from pro_map import empty_map

ROOT = Path(__file__).resolve().parents[1]
SIZES = (10_000, 200_000, 1_000_000, 5_000_000)


def comparison_cases(labels, parallel_controls=False):
    """Keep all revisions in each round using the same synthetic data."""
    return tuple(f"{label}.{mode}" for mode in ("profile", "default", "full") for label in labels) + (
        "esri.statistics", "esri.geometry",
    ) + (("serial.full", "parallel.full") if parallel_controls else ())


CASES = comparison_cases(("baseline", "candidate"))
MARKER = "late@example.invalid"


def revision(root):
    def git(*args):
        return subprocess.check_output(["git", *args], cwd=root, text=True).strip()
    if git("status", "--porcelain") or (root / "config/metadata-defaults.json").exists():
        raise RuntimeError("Use a clean checkout with no local defaults")
    return git("rev-parse", "HEAD")


def toolbox(root, label):
    # Both versions import the same package name. Keep separate module objects.
    for name in list(sys.modules):
        if name.split(".")[0] == "metadata_author":
            del sys.modules[name]
    loader = importlib.machinery.SourceFileLoader(label, str(root / "src/suggest_metadata.pyt"))
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader(label, loader))
    loader.exec_module(module)
    for helper in (module.readers, module.mdgen, module.profile, module.fieldrules):
        assert Path(helper.__file__).resolve().is_relative_to(root / "src")
    return module


def measure(operation):
    """Sample Windows working-set bytes without another package or process."""
    class Counters(ctypes.Structure):
        _fields_ = [("size", ctypes.c_ulong), ("faults", ctypes.c_ulong),
                    ("peak", ctypes.c_size_t), ("current", ctypes.c_size_t),
                    ("other", ctypes.c_size_t * 6)]

    def rss():
        data = Counters()
        data.size = ctypes.sizeof(data)
        if not ctypes.windll.kernel32.K32GetProcessMemoryInfo(ctypes.c_void_p(-1), ctypes.byref(data), data.size):
            raise ctypes.WinError()
        return data.current

    stop = threading.Event()
    initial = peak = rss()
    failures = []

    def sample():
        nonlocal peak
        try:
            while not stop.wait(0.1):
                peak = max(peak, rss())
        except OSError as error:
            failures.append(error)

    monitor = threading.Thread(target=sample)
    monitor.start()
    try:
        start = time.perf_counter()
        result = operation()
        elapsed = time.perf_counter() - start
    finally:
        stop.set()
        monitor.join()
    if failures:
        raise failures[0]
    return result, {"seconds": elapsed, "initial_rss": initial, "peak_sampled_rss": max(peak, rss())}


def dataset(arcpy, work, n, polygon):
    gdb = arcpy.management.CreateFileGDB(str(work), "data.gdb")[0]
    sr = arcpy.SpatialReference(4326)
    path = arcpy.management.CreateFeatureclass(
        gdb, "Samples", "POLYGON" if polygon else "POINT", spatial_reference=sr
    )[0]
    arcpy.management.AddField(path, "depth", "LONG")
    arcpy.management.AddField(path, "note", "TEXT")
    # The tool compares this field with the drawn shapes.
    arcpy.management.AddField(path, "area_m2", "DOUBLE")
    with arcpy.da.InsertCursor(path, ["SHAPE@" if polygon else "SHAPE@XY", "depth", "note", "area_m2"]) as cur:
        for i in range(n):
            x, y = i % 2500 / 1000, i // 2500 / 1000
            shape = (x, y)
            if polygon:
                a, b = x + 0.0005, y + 0.0005
                ring = arcpy.Array([arcpy.Point(*p) for p in ((x, y), (x, b), (a, b), (a, y), (x, y))])
                shape = arcpy.Polygon(ring, sr)
            cur.insertRow((shape, i, MARKER if i == n - 1 else "Routine", 3080.0))
    assert int(arcpy.management.GetCount(path)[0]) == n
    blank = Path(arcpy.GetInstallInfo()["InstallDir"]) / "Resources/ArcToolBox/Services/routingservices/data/Blank.aprx"
    project = arcpy.mp.ArcGISProject(str(shutil.copyfile(blank, work / "trial.aprx")))
    m = empty_map(project, work, "Survey")
    return project, m, m.addDataFromPath(path)


def verify(layer, n, mode):
    assert layer["count"] == n and layer["empty_shapes"] == 0
    fields = {f["name"]: f for f in layer["fields"]}
    number, note = fields["depth"], fields["note"]
    assert number["range"] == [0, n - 1] and number["filled"] == n
    assert note["personal"] and note["filled"] == n
    assert set(note).isdisjoint({"values", "range", "distinct", "longest", "stats"})
    assert MARKER not in repr(layer)
    if mode == "profile":
        assert not number.get("stats")
    else:
        assert number["stats"]["median"] == (n - 1) / 2
    if mode == "full":
        assert layer["geometry_check"] == "done" and layer["geometry_problems"] == 0
    else:
        assert layer["geometry_check"] == "not requested"
    return {"count": n, "range": number["range"], "hidden": True,
            "median": number.get("stats", {}).get("median"), "problems": layer["geometry_problems"]}


def author(module, m, work, n, mode):
    if mode == "profile":
        layers, timing = measure(lambda: module.readers.profile_layers(m, stats=False, geometry_check=False))
    else:
        tool = module.SuggestMetadata()
        params = tool.getParameterInfo()
        params[0].value, params[1].value = str(work), m.name
        answers = {"title_en": "Samples", "purpose_en": "Measure sample coverage.", "owner": "Survey team",
                   "classification": "Public", "update_frequency": "Daily", "licence_id": "CC-BY-4.0",
                   "topic_category": "location"}
        for p in params[2:]:
            if p.name in answers:
                p.value = answers[p.name]
        options = {p.name: p for p in params}
        assert options["statistics"].value and not options["geometry_check"].value
        if mode == "full":
            options["geometry_check"].value = True
        if "shown_values" in options:
            # The private note hides the range of the number beside it, and the check below needs that range.
            options["shown_values"].values = [["Samples", "depth", "depth (Integer)", True]]
        log = []
        messages = SimpleNamespace(addMessage=log.append, addWarningMessage=log.append, addErrorMessage=log.append)
        _, timing = measure(lambda: tool.execute(params, messages))
        saved = (work / "metadata/Survey.json").read_bytes()
        doc = json.loads((work / "metadata/Survey.profile.json").read_bytes())
        assert doc["format"] == 1 and doc["answers"] == hashlib.sha256(saved).hexdigest()
        assert MARKER not in json.dumps([log, doc, json.loads(saved), m.metadata.description])
        layers = doc["layers"]
    assert len(layers) == 1
    return timing, verify(layers[0], n, mode)


def esri(arcpy, layer, n, mode):
    # Use exactly the numeric field that the toolbox sends to Esri. Never pass the sensitive note.
    ws = arcpy.env.scratchGDB
    name = "trial" + uuid.uuid4().hex
    table = str(Path(ws) / name)
    try:
        if mode == "statistics":
            _, timing = measure(lambda: arcpy.management.FieldStatisticsToTable(
                layer, ["depth"], ws, [["NUMERIC", name]]))
            with arcpy.da.SearchCursor(table, ["FieldName", "Median"]) as cur:
                [(field, median)] = list(cur)
            assert field == "depth" and float(median) == (n - 1) / 2
            return timing, {"median": float(median)}
        _, timing = measure(lambda: arcpy.management.CheckGeometry(layer, table))
        assert int(arcpy.management.GetCount(table)[0]) == 0
        return timing, {"problems": 0}
    finally:
        if arcpy.Exists(table):
            arcpy.management.Delete(table)


def schedule(trials, cases=CASES):
    for trial in range(trials + 1):
        start = trial % len(cases)
        for case in cases[start:] + cases[:start]:
            yield trial, case


def summarize(samples, trials):
    assert len(samples) == trials and {row["trial"] for row in samples} == set(range(1, trials + 1))
    return {key: statistics.median(row[key] for row in samples)
            for key in ("seconds", "initial_rss", "peak_sampled_rss")}


def compare(arcpy, work, roots, n, trials, emit, parallel_controls=False):
    polygon = n in (200, 200_000)
    project, m, layer = dataset(arcpy, work, n, polygon)
    modules = {label: toolbox(root, label) for label, root in roots.items()}
    for module in modules.values():
        module.current = lambda: project
    cases = comparison_cases(roots, parallel_controls)
    factor = arcpy.env.parallelProcessingFactor
    reference = None
    results = {case: [] for case in cases}
    for trial, case in schedule(trials, cases):
        name, mode = case.split(".")
        if name == "esri":
            timing, check = esri(arcpy, layer, n, mode)
        else:
            folder = work / f"{case}-{trial}"
            folder.mkdir()
            if name in {"serial", "parallel"}:
                value = "0" if name == "serial" else "50%"
                with arcpy.EnvManager(parallelProcessingFactor=value):
                    assert str(arcpy.env.parallelProcessingFactor) == value
                    timing, check = author(modules["candidate"], m, folder, n, mode)
                    assert str(arcpy.env.parallelProcessingFactor) == value
            else:
                timing, check = author(modules[name], m, folder, n, mode)
            if parallel_controls and mode == "full" and name in {"candidate", "serial", "parallel"}:
                answer = (folder / "metadata/Survey.json").read_bytes()
                profile = json.loads((folder / "metadata/Survey.profile.json").read_bytes())
                del profile["profiled"]  # A batch may run past midnight.
                if reference is None:
                    reference = answer, profile
                assert reference == (answer, profile)
        assert arcpy.env.parallelProcessingFactor == factor
        row = {"trial": trial, "case": case, **timing, "verified": check}
        emit(event="trial" if trial else "warmup", rows=n, geometry="polygon" if polygon else "point", **row)
        if trial:
            results[case].append(row)
    assert int(arcpy.management.GetCount(layer)[0]) == n
    for case, samples in results.items():
        emit(event="median", rows=n, case=case, **summarize(samples, trials))


def run(args, stream):
    import arcpy
    import arcpy.metadata

    def emit(**data):
        print(json.dumps(data, allow_nan=False), file=stream, flush=True)

    roots = {"baseline": args.baseline.resolve(), "candidate": ROOT}
    for i, root in enumerate(args.reference, 1):
        roots[f"reference{i}"] = root.resolve()
    commits = {label: revision(root) for label, root in roots.items()}
    if len(set(commits.values())) != len(commits):
        raise ValueError("Use a distinct revision for each comparison")
    info = arcpy.GetInstallInfo()
    emit(event="start", commits=commits, pro=info["Version"], build=info["BuildNumber"],
         python=sys.version, sizes=args.sizes, trials=args.trials,
         parallel_controls=args.parallel_controls, initial_factor=arcpy.env.parallelProcessingFactor)
    for n in args.sizes:
        with tempfile.TemporaryDirectory(prefix="trial_", ignore_cleanup_errors=True) as folder:
            try:
                with arcpy.EnvManager(workspace=folder, scratchWorkspace=folder), \
                        arcpy.LogMetadata(False), arcpy.LogHistory(False):
                    compare(arcpy, Path(folder), roots, n, args.trials, emit, args.parallel_controls)
            finally:
                arcpy.management.ClearWorkspaceCache()
    emit(event="complete", trials=args.trials * len(comparison_cases(roots, args.parallel_controls)) * len(args.sizes))


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Run with assertions enabled")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", type=Path, required=True)
    parser.add_argument("--reference", action="append", type=Path, default=[],
                        help="Additional clean checkout to compare in the same reservation. Repeat for more revisions.")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--parallel-controls", action="store_true",
                        help="Repeat the candidate full run with factors 0 and 50 percent. Verify identical outputs.")
    parser.add_argument("--trials", type=int, default=5)
    parser.add_argument("--sizes", nargs="+", type=int, default=SIZES)
    args = parser.parse_args()
    if args.trials < 1 or len(set(args.sizes)) != len(args.sizes) or not set(args.sizes) <= {*SIZES, 100, 200}:
        parser.error("Specify positive trials and distinct supported sizes")
    with args.output.open("x", encoding="utf-8") as stream:
        run(args, stream)
