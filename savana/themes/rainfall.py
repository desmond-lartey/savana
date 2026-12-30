"""Theme 3 — choosing a rainfall product for the study region."""

from __future__ import annotations

from . import Param, Step, Theme, register_theme

THEME = Theme(
    id="rainfall",
    order=30,
    title="3 · Rainfall products: which one to use",
    description=("Validates global precipitation products (CHIRPS, ERA5-Land, GPM IMERG, MERRA-2, PERSIANN-CDR, "
                 "TerraClimate) against rain gauges per ecological zone and scores them for applications. "
                 "Used to justify the rainfall data of the RUE test."),
    reference="savana.rainfall (West Africa gauge network by default).",
    steps=[
        Step(
            id="rainfall.assessment", number="1", title="Validate and rank rainfall products",
            summary="Gauge-to-product comparison per zone, rain-day detection, and an application-weighted score.",
            method=("Daily product values are extracted at the gauges; bias, correlation, RMSE, KGE and "
                    "detection scores are computed per zone and combined with application weights."),
            run="savana.rainfall.steps:step_assessment",
            params=[Param("start", "Start date", "str", "2001-01-01"), Param("end", "End date", "str", "2020-12-31"),
                    Param("stations", "Gauge stations", "file", "", "CSV/GeoJSON; empty = West Africa default"),
                    Param("obs_source", "Gauge data source", "choice", "download", choices=["download", "ee_asset", "csv"]),
                    Param("obs_csv", "Gauge observations CSV", "file", "", "Only for source 'csv'")],
            outputs="Decision workbook (Excel) and a written summary.", long_running=True),
    ],
)

register_theme(THEME)
