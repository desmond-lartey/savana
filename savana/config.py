"""Shared defaults: the land-system scheme, palettes and data sources.

Every public function in savana takes these as defaults only, so a study of
another savanna can pass its own class scheme, years or datasets.
"""

from __future__ import annotations

CLASS_PROPERTY = "landSystem"

# Six-class land-system scheme used in Paper 1 and Paper 2 (Table 1 of Paper 1).
DEFAULT_CLASS_INFO: dict[int, dict[str, str]] = {
    1: {"name": "Core Woodland", "short": "Core Woodland", "color": "1a6b1a"},
    2: {"name": "Open Woodland / Tree Savanna", "short": "Open Woodland", "color": "74c476"},
    3: {"name": "Shrub-Transition Savanna", "short": "Shrub-Transition", "color": "c7e9c0"},
    4: {"name": "Grassland Systems", "short": "Grassland", "color": "ffff99"},
    5: {"name": "Riparian / Wetland Vegetation", "short": "Riparian/Wetland", "color": "4292c6"},
    6: {"name": "Anthropogenic Disturbance", "short": "Anthropogenic", "color": "d73027"},
}

DEFAULT_RANDOM_SEED = 42

# Earth Engine datasets ---------------------------------------------------
S2_TOA = "COPERNICUS/S2_HARMONIZED"
CLOUD_SCORE_PLUS = "GOOGLE/CLOUD_SCORE_PLUS/V1/S2_HARMONIZED"
EMBEDDINGS = "GOOGLE/SATELLITE_EMBEDDING/V1/ANNUAL"
CHIRPS_DAILY = "UCSB-CHG/CHIRPS/DAILY"
DYNAMIC_WORLD = "GOOGLE/DYNAMICWORLD/V1"
META_CANOPY_HEIGHT = "projects/sat-io/open-datasets/facebook/meta-canopy-height"
MERIT_HYDRO = "MERIT/Hydro/v1_0_1"
HLS_L30 = "NASA/HLS/HLSL30/v002"
HLS_S30 = "NASA/HLS/HLSS30/v002"
SENTINEL1_GRD = "COPERNICUS/S1_GRD"
HANSEN_GFC = "UMD/hansen/global_forest_change_2024_v1_12"
MODIS_BURNED_AREA = "MODIS/061/MCD64A1"


def class_codes(class_info: dict | None = None) -> list[int]:
    """Class codes in ascending order."""
    return sorted(class_info or DEFAULT_CLASS_INFO)


def class_names(class_info: dict | None = None, short: bool = False) -> list[str]:
    """Class names ordered by code."""
    info = class_info or DEFAULT_CLASS_INFO
    key = "short" if short else "name"
    return [info[k].get(key, info[k]["name"]) for k in sorted(info)]


def class_palette(class_info: dict | None = None) -> list[str]:
    """Hex palette (no '#') ordered by class code."""
    info = class_info or DEFAULT_CLASS_INFO
    return [info[k]["color"] for k in sorted(info)]


def class_vis_params(class_info: dict | None = None) -> dict:
    """Earth Engine visualisation parameters for a land-system image."""
    codes = class_codes(class_info)
    return {"min": codes[0], "max": codes[-1], "palette": class_palette(class_info)}


def legend(class_info: dict | None = None) -> list[dict]:
    """Legend entries ``[{'value', 'label', 'color'}]`` for map hosts (QGIS, leafmap)."""
    info = class_info or DEFAULT_CLASS_INFO
    return [{"value": k, "label": info[k]["name"], "color": "#" + info[k]["color"]} for k in sorted(info)]
