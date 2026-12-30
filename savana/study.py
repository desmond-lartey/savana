"""Step 0 of every theme: the study area and where results go."""

from __future__ import annotations

from . import ee_utils
from .session import Session, StepResult


def step_study_area(session: Session, aoi: str = "", name_filter: str = "", study_name: str = "",
                    asset_root: str = "", drive_folder: str = "", crs: str = "") -> StepResult:
    """Set (or check) the study area, the asset folder and the export projection."""
    session.update(aoi=aoi or None, name_filter=name_filter or None, study_name=study_name or None,
                   asset_root=asset_root or None, drive_folder=drive_folder or None, crs=crs or None)
    region = session.region()
    crs_used = session.projection()
    area = region.area(maxError=10).divide(1e6).getInfo()
    if session.asset_root:
        from .ee_init import ensure_asset_folder

        ensure_asset_folder(session.asset_root)
    session.save()
    import ee

    outline = ee.Image().byte().paint(ee.FeatureCollection([ee.Feature(region)]), 1, 2)
    return StepResult(
        message=(f"Study area {session.study_name}: {area:,.1f} km², exports in {crs_used}. "
                 f"Assets go to {session.asset_root or '(not set: needed for the export steps)'}; "
                 f"files to Google Drive/{session.drive_folder} and to the outputs folder."),
        layers=[ee_utils.tile_layer(outline, {"palette": ["000000"]}, "Study area")],
        outputs={"area_km2": area, "crs": crs_used})
