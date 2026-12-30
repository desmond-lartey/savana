"""Add step results to the QGIS project."""

from __future__ import annotations

import os
from urllib.parse import quote

from qgis.core import QgsProject, QgsRasterLayer, QgsVectorLayer

GROUP = "Savana"


def _group(name: str):
    root = QgsProject.instance().layerTreeRoot()
    g = root.findGroup(GROUP) or root.insertGroup(0, GROUP)
    return g.findGroup(name) or g.addGroup(name) if name else g


def add_tile_layer(url: str, name: str, subgroup: str = "") -> bool:
    """Earth Engine preview tiles (XYZ). They are rendered by Earth Engine and expire after some hours."""
    uri = f"type=xyz&url={quote(url, safe=':/{}')}&zmin=0&zmax=18"
    layer = QgsRasterLayer(uri, name, "wms")
    if not layer.isValid():
        return False
    QgsProject.instance().addMapLayer(layer, False)
    _group(subgroup).insertLayer(0, layer)
    return True


def add_table(path: str, name: str = "", subgroup: str = "") -> bool:
    """A CSV result table (no geometry) for the attribute table and joins."""
    if not os.path.isfile(path):
        return False
    uri = "file:///" + path.replace("\\", "/").lstrip("/") + "?delimiter=,&detectTypes=yes&geomType=none"
    layer = QgsVectorLayer(uri, name or os.path.splitext(os.path.basename(path))[0], "delimitedtext")
    if not layer.isValid():
        return False
    QgsProject.instance().addMapLayer(layer, False)
    _group(subgroup).insertLayer(0, layer)
    return True
