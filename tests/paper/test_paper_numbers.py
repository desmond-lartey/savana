"""Reproduce the published numbers of Paper 2 from its result tables.

The study data are not part of the repository. Put the files in a folder and
set ``SAVANA_PAPER_DATA`` to run these tests::

    transitions_v42.csv, transitions_v42_thin16.csv, accuracy_book2.xlsx,
    Kogyae_corroboration_<a>_<b>.csv, Kogyae_corroboration_strata_area_<a>_<b>.csv
"""

import os
from pathlib import Path

import pandas as pd
import pytest

from savana.session import Session, StepResult, run_step

DATA = Path(os.environ.get("SAVANA_PAPER_DATA", "__missing__"))
pytestmark = pytest.mark.skipif(not DATA.exists(), reason="SAVANA_PAPER_DATA not set")


@pytest.fixture(scope="module")
def session(tmp_path_factory):
    wd = tmp_path_factory.mktemp("kogyae")
    s = Session.load(wd)
    s.update(study_name="Kogyae")
    s.save()
    book = pd.read_excel(DATA / "accuracy_book2.xlsx", sheet_name=None)
    lab = book["labels"].rename(columns={"map_class": "map_name", "map_class_code": "map_class"})
    lab[["point_id", "year", "map_class"]].to_csv(wd / "full.csv", index=False)
    lab[["point_id", "year", "ref_code"]].to_csv(wd / "labels.csv", index=False)
    px = book["map_area_pixels"]
    strata = pd.concat([pd.DataFrame({"year": y, "class_code": px["class_code"], "pixels": px[f"pixels_{y}"]})
                        for y in (2017, 2025)])
    strata.to_csv(wd / "strata.csv", index=False)
    return s


def test_accuracy(session):
    wd = Path(session.workdir)
    res = run_step("landchange.accuracy", session, labels_csv=str(wd / "labels.csv"),
                   full_csv=str(wd / "full.csv"), strata_csv=str(wd / "strata.csv"))
    oa = res.outputs["overall_accuracy"]
    assert oa["2017"] == pytest.approx([87.3, 6.1], abs=0.06)
    assert oa["2025"] == pytest.approx([89.5, 5.1], abs=0.06)


def test_intensity_and_robustness(session):
    res = run_step("landchange.intensity", session, transitions_csv=str(DATA / "transitions_v42.csv"),
                   thin16_csv=str(DATA / "transitions_v42_thin16.csv"))
    iv = pd.read_csv(res.tables["ia_interval"])
    assert iv["S_t"].round(3).tolist() == [0.098, 0.734, 1.625]
    assert iv["U"].iloc[0] == pytest.approx(0.819, abs=5e-4)
    assert iv["verdict"].tolist() == ["slow", "slow", "fast"]
    cmp = pd.read_csv(res.tables["robustness_comparison"])
    s = cmp.groupby("level")["agree"].sum()
    assert (s["interval"], s["category"]) == (3, 32)


def test_hypothetical_errors(session):
    session.record("landchange.transitions", StepResult(outputs={"transitions_csv": str(DATA / "transitions_v42.csv")}))
    res = run_step("landchange.hypothetical_errors", session)
    t = pd.read_csv(res.tables["hypothetical_vs_measured"])
    gains = t[(t["interval"] == "2021–2025") & t["result"].str.startswith("gain")]
    assert gains["hypothetical_error_pct"].tolist() == pytest.approx([89.4, 3.7, 84.6, 76.8, 78.3, 82.1], abs=0.06)


def test_corroboration(session):
    session.record("landchange.corroboration_sample",
                   StepResult(outputs={"corroboration_intervals": "2017-2021, 2021-2025"}))
    res = run_step("landchange.corroboration", session, samples_folder=str(DATA))
    t = pd.read_csv(res.tables["corroboration"])
    main = t[t["rule"].str.startswith("change")].set_index("interval")
    assert main.loc["2021-2025", "corroborated_km2"] == pytest.approx(14.50, abs=0.01)
    assert main.loc["2017-2021", "corroborated_km2"] == pytest.approx(4.72, abs=0.01)
