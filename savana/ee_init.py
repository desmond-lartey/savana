"""Earth Engine start-up and study-area (AOI) loading.

The papers used one park from a parks asset filtered by ``NAME``. Any other
study area can be given as an Earth Engine asset ID, a local GeoJSON /
Shapefile / GeoPackage, a ``geopandas.GeoDataFrame`` or an ``ee.Geometry``.
"""

from __future__ import annotations

import json
import os
from typing import TYPE_CHECKING, Any

if (
    TYPE_CHECKING
):  # pragma: no cover - only for static analysis/IDE, never imported at runtime
    import ee

_EE_INITIALIZED = False


def initialize(project: str | None = None, force: bool = False, authenticate: bool = False) -> None:
    """Initialise the Earth Engine Python API.

    Args:
        project: Google Cloud project registered for Earth Engine. Falls back to
            the ``EARTHENGINE_PROJECT`` environment variable.
        force: Re-initialise even if already initialised in this process.
        authenticate: Run the browser sign-in first if initialisation fails.
            Left off by default so scripts and the QGIS plugin never block on a
            hidden browser prompt; use :func:`authenticate` once per machine.
    """
    global _EE_INITIALIZED
    import ee

    if _EE_INITIALIZED and not force:
        return
    project = project or os.environ.get("EARTHENGINE_PROJECT") or None
    try:
        ee.Initialize(project=project)
    except Exception:
        if not authenticate:
            raise
        ee.Authenticate()
        ee.Initialize(project=project)
    _EE_INITIALIZED = True


def authenticate() -> None:
    """Run the one-time Earth Engine browser sign-in for this machine."""
    import ee

    ee.Authenticate()


def utm_epsg(geometry: "ee.Geometry") -> str:
    """Return the WGS 84 / UTM EPSG code of the zone containing ``geometry``'s centroid.

    Paper 1 and Paper 2 work in EPSG:32630 (Kogyae, UTM 30N); this keeps any
    other study area in its own metric UTM zone.
    """
    lon, lat = geometry.centroid(maxError=100).coordinates().getInfo()
    zone = int((lon + 180) // 6) + 1
    return f"EPSG:{(32600 if lat >= 0 else 32700) + zone}"


def ensure_asset_folder(asset_root: str) -> None:
    """Create an Earth Engine asset folder if it does not exist yet."""
    import ee

    root = asset_root.rstrip("/")
    try:
        ee.data.getAsset(root)
    except Exception:
        ee.data.createFolder(root)


def load_aoi(source: Any, name_filter: str | None = None) -> ee.Geometry:
    """Resolve any of several AOI input types into a single ``ee.Geometry``.

    Args:
        source: One of:
            - ``ee.Geometry`` or ``ee.FeatureCollection`` (used directly)
            - str Earth Engine asset ID, e.g. ``"projects/x/assets/parks"``
            - str path to a local GeoJSON / Shapefile / GeoPackage
            - ``geopandas.GeoDataFrame`` / ``geopandas.GeoSeries``
            - dict GeoJSON geometry or feature
        name_filter: If ``source`` resolves to a FeatureCollection with
            multiple features (e.g. a parks database), filter to the
            feature(s) whose ``NAME`` property equals this value before
            dissolving to a single geometry. If the asset uses a
            different property name, filter it yourself beforehand and
            pass an ``ee.Geometry`` instead.

    Returns:
        ee.Geometry: a single (possibly multi-part) dissolved geometry.
    """
    import ee

    if isinstance(source, ee.Geometry):
        return source

    if isinstance(source, ee.FeatureCollection):
        fc = source
        if name_filter is not None:
            fc = fc.filter(ee.Filter.eq("NAME", name_filter))
        return fc.geometry().dissolve(maxError=1)

    if isinstance(source, dict):
        geom = source.get("geometry", source)
        return ee.Geometry(geom)

    if isinstance(source, str):
        # Earth Engine asset IDs don't have file extensions and aren't
        # local paths; anything with a recognised geo file extension
        # (or that exists on disk) is treated as a local vector file.
        _, ext = os.path.splitext(source)
        if os.path.exists(source) or ext.lower() in (
            ".geojson",
            ".json",
            ".shp",
            ".gpkg",
        ):
            return _load_local_vector(source, name_filter)
        # Otherwise assume it's an EE asset ID.
        fc = ee.FeatureCollection(source)
        if name_filter is not None:
            fc = fc.filter(ee.Filter.eq("NAME", name_filter))
        return fc.geometry().dissolve(maxError=1)

    # geopandas GeoDataFrame / GeoSeries duck-typed via __geo_interface__
    if hasattr(source, "__geo_interface__"):
        return _geodataframe_to_ee_geometry(source)

    raise TypeError(
        f"Unsupported AOI source type: {type(source)!r}. Pass an "
        "ee.Geometry, ee.FeatureCollection, EE asset ID string, local "
        "vector file path, or a geopandas GeoDataFrame."
    )


def _load_local_vector(path: str, name_filter: str | None) -> ee.Geometry:
    import ee

    try:
        import geopandas as gpd
    except ImportError as exc:  # pragma: no cover
        raise ImportError(
            "Reading local vector files requires geopandas. "
            "Install with: pip install geopandas"
        ) from exc

    gdf = gpd.read_file(path)
    if name_filter is not None and "NAME" in gdf.columns:
        gdf = gdf[gdf["NAME"] == name_filter]
    if gdf.crs is not None and gdf.crs.to_epsg() != 4326:
        gdf = gdf.to_crs(epsg=4326)
    geo_json = json.loads(gdf.dissolve().geometry.iloc[0:1].to_json())
    geom = geo_json["features"][0]["geometry"]
    return ee.Geometry(geom)


def _geodataframe_to_ee_geometry(gdf: Any) -> ee.Geometry:
    import ee

    try:
        import geopandas as gpd
    except ImportError as exc:  # pragma: no cover
        raise ImportError(
            "This AOI type requires geopandas. Install with: " "pip install geopandas"
        ) from exc

    if isinstance(gdf, gpd.GeoSeries):
        gdf = gpd.GeoDataFrame(geometry=gdf)
    if gdf.crs is not None and gdf.crs.to_epsg() != 4326:
        gdf = gdf.to_crs(epsg=4326)
    dissolved = gdf.dissolve()
    geo_json = json.loads(dissolved.geometry.iloc[0:1].to_json())
    geom = geo_json["features"][0]["geometry"]
    return ee.Geometry(geom)
