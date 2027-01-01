# SPDX-License-Identifier: Apache-2.0
"""Offline checks for the licensed benchmark protocol."""
import benchmark_pro as benchmark
import pytest


def test_warmup_and_rotation():
    schedule = list(benchmark.schedule(5))
    assert len(schedule) == 6 * len(benchmark.CASES)
    first_cases = []
    for trial in range(6):
        cases = [name for round_no, name in schedule if round_no == trial]
        assert sorted(cases) == sorted(benchmark.CASES)
        first_cases.append(cases[0])
    assert len(set(first_cases)) == 6


def test_medians_require_all_measured_rounds_and_exclude_warmup():
    def sample(i):
        return {"trial": i, "seconds": i * 2, "initial_rss": 20, "peak_sampled_rss": 20 + i}
    rows = [sample(i) for i in (3, 1, 4, 2, 5)]
    assert benchmark.summarize(rows, 5) == {"seconds": 6, "initial_rss": 20, "peak_sampled_rss": 23}
    for incomplete in (rows[:-1], rows[:-1] + [sample(0)], rows[:-1] + [sample(3)]):
        with pytest.raises(AssertionError):
            benchmark.summarize(incomplete, 5)


def test_invalid_measurements_do_not_count_as_success():
    number = {"name": "depth", "filled": 100, "range": [0, 99], "stats": {"median": 49.5}}
    note = {"name": "note", "personal": True, "filled": 100}
    layer = {"count": 100, "empty_shapes": 0, "fields": [number, note],
             "geometry_check": "done", "geometry_problems": 0}
    assert benchmark.verify(layer, 100, "full")["median"] == 49.5
    for change in ({"count": 99}, {"geometry_check": "failed"}, {"geometry_problems": 1},
                   {"fields": [number, dict(note, values=[])]},
                   {"fields": [dict(number, stats={"median": 50}), note]}):
        with pytest.raises(AssertionError):
            benchmark.verify({**layer, **change}, 100, "full")


def test_extra_revisions_cover_every_mode_and_keep_one_pair_of_native_controls():
    labels = ("baseline", "candidate", "reference1", "reference2")
    cases = benchmark.comparison_cases(labels)
    rounds = list(benchmark.schedule(5, cases))
    for trial in range(6):
        seen = [case for index, case in rounds if index == trial]
        assert len(seen) == len(set(seen)) == 14
        assert set(seen) == {f"{label}.{mode}" for label in labels for mode in ["profile", "default", "full"]} | {
            "esri.statistics", "esri.geometry"}


def test_parallel_comparison_keeps_the_regular_controls_and_rotates_both_factors():
    labels = ("baseline", "candidate", "reference1", "reference2")
    cases = benchmark.comparison_cases(labels, parallel_controls=True)
    assert cases == benchmark.comparison_cases(labels) + ("serial.full", "parallel.full")
    assert len(set(cases)) == 16
    rounds = list(benchmark.schedule(5, cases))
    for name in cases:
        assert [trial for trial, case in rounds if case == name] == list(range(6))
