"""Pieces shared by the theme declarations."""

from __future__ import annotations

from . import Param, Step


def study_area_step(theme_id: str) -> Step:
    return Step(
        id=f"{theme_id}.study_area", number="0", title="Study area and output folders",
        summary="Choose the study area, the Earth Engine asset folder and the Google Drive folder.",
        method=("The study area is an Earth Engine asset or a local vector file (one feature can be picked by "
                "its NAME). Exports use the UTM zone of the study area unless a projection is given."),
        run="savana.study:step_study_area",
        params=[
            Param("aoi", "Study area", "asset", "", "Earth Engine asset ID or path to a GeoJSON/Shapefile/GeoPackage"),
            Param("name_filter", "Feature NAME", "str", "", "Keep only the feature whose NAME equals this"),
            Param("study_name", "Short study name", "str", "", "Used in file and asset names"),
            Param("asset_root", "Asset folder", "str", "", "e.g. projects/<project>/assets/<study>"),
            Param("drive_folder", "Google Drive folder", "str", "", "Folder for exported files"),
            Param("crs", "Projection", "str", "", "Empty = UTM zone of the study area (e.g. EPSG:32630)"),
        ],
        outputs="Study area outline, area (km²), export projection.")
