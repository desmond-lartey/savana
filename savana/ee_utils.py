"""Small Earth Engine helpers shared by the themes: map tiles, exports and tables."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from . import config


def tile_layer(image, vis: dict, name: str, legend: list | None = None) -> dict[str, Any]:
    """XYZ tile layer of an ``ee.Image`` for QGIS, leafmap or geemap."""
    map_id = image.getMapId(vis)
    return {"name": name, "kind": "xyz", "url": map_id["tile_fetcher"].url_format, "legend": legend or []}


def land_system_layer(image, name: str, class_info: dict | None = None) -> dict[str, Any]:
    """Tile layer of a land-system map with the class palette and legend."""
    return tile_layer(image, config.class_vis_params(class_info), name, config.legend(class_info))


def export_image_to_asset(image, asset_id: str, region, crs: str, scale: float | None = None,
                          crs_transform: list | None = None, description: str | None = None,
                          pyramiding: str = "mode") -> dict[str, Any]:
    """Start an image export to an Earth Engine asset."""
    import ee

    kw: dict[str, Any] = dict(image=image, assetId=asset_id, region=region, crs=crs, maxPixels=1e10,
                              pyramidingPolicy={".default": pyramiding},
                              description=(description or asset_id.split("/")[-1])[:100])
    if crs_transform:
        kw["crsTransform"] = crs_transform
    else:
        kw["scale"] = scale
    task = ee.batch.Export.image.toAsset(**kw)
    task.start()
    return {"id": task.id, "description": kw["description"], "target": asset_id}


def export_image_to_drive(image, name: str, folder: str, region, crs: str, scale: float | None = None,
                          crs_transform: list | None = None) -> dict[str, Any]:
    """Start an image export (GeoTIFF) to Google Drive."""
    import ee

    kw: dict[str, Any] = dict(image=image, description=name[:100], folder=folder, fileNamePrefix=name,
                              region=region, crs=crs, maxPixels=1e10)
    if crs_transform:
        kw["crsTransform"] = crs_transform
    else:
        kw["scale"] = scale
    task = ee.batch.Export.image.toDrive(**kw)
    task.start()
    return {"id": task.id, "description": name, "target": f"Drive/{folder}/{name}.tif"}


def export_table_to_asset(collection, asset_id: str) -> dict[str, Any]:
    import ee

    desc = asset_id.split("/")[-1][:100]
    task = ee.batch.Export.table.toAsset(collection=collection, description=desc, assetId=asset_id)
    task.start()
    return {"id": task.id, "description": desc, "target": asset_id}


def export_table_to_drive(collection, name: str, folder: str, selectors: list | None = None) -> dict[str, Any]:
    import ee

    kw: dict[str, Any] = dict(collection=collection, description=name[:100], folder=folder,
                              fileNamePrefix=name, fileFormat="CSV")
    if selectors:
        kw["selectors"] = selectors
    task = ee.batch.Export.table.toDrive(**kw)
    task.start()
    return {"id": task.id, "description": name, "target": f"Drive/{folder}/{name}.csv"}


def table_or_export(collection, path: Path, folder: str, columns: list | None = None):
    """Fetch a small feature collection as a CSV; if Earth Engine times out, export it to Drive.

    Returns ``(path or None, task or None)``.
    """
    import pandas as pd

    try:
        feats = collection.getInfo()["features"]
        df = pd.DataFrame([f["properties"] for f in feats])
        if columns:
            df = df[[c for c in columns if c in df.columns]]
        path.parent.mkdir(parents=True, exist_ok=True)
        df.to_csv(path, index=False)
        return str(path), None
    except Exception:
        return None, export_table_to_drive(collection, path.stem, folder, columns)


def task_status(task_ids: list[str] | None = None) -> list[dict[str, Any]]:
    """State of Earth Engine tasks (all recent tasks when ``task_ids`` is empty)."""
    import ee

    tasks = ee.data.getTaskList()
    out = []
    for t in tasks:
        if task_ids and t.get("id") not in task_ids:
            continue
        out.append({k: t.get(k) for k in ("id", "description", "state", "error_message")})
    return out[:50]


def asset_exists(asset_id: str) -> bool:
    import ee

    try:
        ee.data.getAsset(asset_id)
        return True
    except Exception:
        return False
