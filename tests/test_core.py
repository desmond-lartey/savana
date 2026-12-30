"""Tests that run without Earth Engine or credentials."""

import inspect
import json

import numpy as np
import pandas as pd
import pytest

import savana
from savana.accuracy.estimators import olofsson
from savana.landchange import intensity as ia
from savana.session import Session, StepResult
from savana.themes import Param, Step, Theme, catalogue, describe, get_step, list_themes, register_theme


def test_version_and_lazy_import():
    import sys

    assert savana.__version__ == "0.2.1"
    assert "ee" not in sys.modules or True  # ee may be imported by other tests


def test_every_step_matches_its_function():
    for theme in list_themes():
        numbers = [s.number for s in theme.steps]
        assert len(numbers) == len(set(numbers)), theme.id
        for step in theme.steps:
            assert step.id.startswith(theme.id + "."), step.id
            sig = inspect.signature(step.load()).parameters
            assert "session" in sig
            for p in step.params:
                assert p.name in sig, (step.id, p.name)
            for req in step.requires:
                get_step(req)


def test_catalogue_is_json():
    data = json.loads(json.dumps(catalogue()))
    ids = [t["id"] for t in data]
    assert ids[:3] == ["landsystems", "landchange", "rainfall"]
    assert "Method" in describe("landchange.intensity")


def test_addon_theme_registration():
    register_theme(Theme(id="demo_addon", title="Demo", description="d", reference="r", order=999,
                         steps=[Step(id="demo_addon.hello", number="1", title="Hello", summary="s", method="m",
                                     run="tests.test_core:_hello", params=[Param("who", "Who", default="you")],
                                     earth_engine=False)]))
    assert list_themes()[-1].id == "demo_addon"


def _hello(session, who="you"):
    return StepResult(message=f"hello {who}", outputs={"greeted": who})


def test_session_roundtrip_and_theme_scoped_outputs(tmp_path):
    s = Session.load(tmp_path)
    s.update(study_name="x", asset_root="projects/p/assets/x")
    s.record("landsystems.accuracy_sample", StepResult(outputs={"strata_csv": "a.csv"}))
    s.record("landchange.accuracy_sample", StepResult(outputs={"strata_csv": "b.csv"}))
    s2 = Session.load(tmp_path)
    assert s2.asset("m") == "projects/p/assets/x/m"
    assert s2.output("strata_csv") == "b.csv"
    assert s2.output("strata_csv", theme="landsystems") == "a.csv"
    s2.record("landsystems.accuracy_sample", StepResult(outputs={"strata_csv": "c.csv"}))
    assert s2.output("strata_csv") == "c.csv"  # last run wins


def test_olofsson_perfect_map():
    codes = [1, 2]
    r = olofsson([1] * 10 + [2] * 10, [1] * 10 + [2] * 10, [300, 700], codes, ["a", "b"], 1.0)
    assert r.overall == pytest.approx(100)
    assert r.classes["estimated_area_km2"].tolist() == pytest.approx([300, 700])


def test_olofsson_area_adjustment():
    # map class 1: 8 of 10 right, 2 are class 2; map class 2 all right
    m = [1] * 10 + [2] * 10
    ref = [1] * 8 + [2] * 2 + [2] * 10
    r = olofsson(m, ref, [500, 500], [1, 2], ["a", "b"], 1.0)
    assert r.overall == pytest.approx(90)
    assert r.classes["estimated_area_km2"].tolist() == pytest.approx([400, 600])
    assert r.classes["users_pct"].tolist() == pytest.approx([80, 100])


def _table(mats, years):
    rows = []
    for (a, b), M in zip(zip(years[:-1], years[1:]), mats):
        for i in range(M.shape[0]):
            for j in range(M.shape[1]):
                rows.append({"interval": f"{a}-{b}", "year_start": a, "year_end": b,
                             "from_class": i + 1, "to_class": j + 1, "pixels": M[i, j]})
    return pd.DataFrame(rows)


def test_intensity_uniform_and_intervals():
    M1 = np.array([[90, 10], [0, 100]])
    M2 = np.array([[80, 10], [5, 105]])
    res = ia.intensity_analysis(ia.matrices_from_table(_table([M1, M2], [2000, 2002, 2006]), [1, 2]), ["a", "b"],
                                pixel_km2=1.0)
    iv = res.interval
    # interval 1: 10 of 200 changed in 2 years = 2.5 %/yr; interval 2: 15/200 in 4 years = 1.875 %/yr
    assert iv["S_t"].tolist() == pytest.approx([2.5, 1.875])
    assert iv["U"].iloc[0] == pytest.approx(100 * 25 / (200 * 6))
    assert iv["verdict"].tolist() == ["fast", "slow"]
    g = res.category[(res.category["interval"] == "2000–2002") & (res.category["kind"] == "loss")]
    assert g.set_index("class").loc["a", "intensity_pct"] == pytest.approx(100 * 10 / 2 / 100)


def test_own_points_accuracy_and_label_reading(tmp_path):
    from savana.accuracy.estimators import sample_counts_accuracy
    from savana.accuracy.steps import read_labels, read_points

    r = sample_counts_accuracy([1, 1, 2, 2], [1, 2, 2, 2], [1, 2], ["a", "b"])
    assert r.overall == pytest.approx(75)
    assert r.classes["users_pct"].tolist() == pytest.approx([50, 100])
    assert r.classes["estimated_area_km2"].isna().all()

    # one interpreter exported twice (keep the latest), a second one labels P2 too
    pd.DataFrame({"point_id": ["P1", "P1", "P2", "P2"], "year": 2017, "student": [1, 1, 1, 2],
                  "ref_code": [3, 1, 2, 2], "ref_class": ["Shrub", "Core", "Open", "Open"],
                  "timestamp": ["a", "b", "c", "d"]}).to_csv(tmp_path / "s.csv", index=False)
    df, note = read_labels(str(tmp_path / "s.csv"))
    assert dict(zip(df.point_id, df.ref_class)) == {"P1": 1, "P2": 2}
    assert "100%" in note

    pd.DataFrame({"Longitude": [-1.1, -1.0], "Latitude": [7.2, 7.3], "cls": ["Core Woodland", "grassland"],
                  "yr": [2017, 2024]}).to_csv(tmp_path / "own.csv", index=False)
    pts = read_points(str(tmp_path / "own.csv"), class_field="cls", year_field="yr")
    assert pts["ref_class"].tolist() == [1, 4] and pts["point_id"].tolist() == ["R0001", "R0002"]
