"""Step function of the rainfall theme."""

from __future__ import annotations

from ..session import Session, StepResult


def step_assessment(session: Session, start: str = "2001-01-01", end: str = "2020-12-31", stations: str = "",
                    obs_source: str = "download", obs_csv: str = "") -> StepResult:
    """Validate the rainfall products against gauges and write the decision workbook."""
    from .pipeline import RainfallAssessment

    ra = RainfallAssessment(stations=stations or None, ee_project=session.project or None)
    kw = {"obs_csv": obs_csv} if obs_source == "csv" else {}
    ra.run(start=start, end=end, obs_source=obs_source, **kw)
    out = session.file(f"{session.study_name}_rainfall_decision_tool.xlsx")
    ra.export_workbook(out)
    tables = {}
    for name, df in (("rainfall_scores", ra.scores_df), ("rainfall_ranking", ra.ranking_df)):
        if df is not None:
            p = session.file(f"{session.study_name}_{name}.csv")
            df.to_csv(p, index=False)
            tables[name] = str(p)
    return StepResult(message=ra.summarize(), tables=tables, files={"decision_workbook": str(out)})
