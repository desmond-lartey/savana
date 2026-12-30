"""Add step results to the QGIS project."""

from __future__ import annotations

import contextlib
import os
from urllib.parse import quote

from qgis.core import QgsProject, QgsRasterLayer, QgsVectorLayer
from qgis.PyQt.QtCore import QUrl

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
    url = QUrl.fromLocalFile(os.path.abspath(path))
    url.setQuery("delimiter=,&detectTypes=yes&geomType=none")
    name = name or os.path.splitext(os.path.basename(path))[0]
    layer = QgsVectorLayer(bytes(url.toEncoded()).decode(), name, "delimitedtext")
    if not layer.isValid():
        return False
    QgsProject.instance().addMapLayer(layer, False)
    _group(subgroup).insertLayer(0, layer)
    return True


def add_vector(path: str, name: str, subgroup: str = "", colour_field: str = "year") -> bool:
    """A local vector file (e.g. sample points as GeoJSON), coloured by ``colour_field`` if it exists."""
    if not os.path.isfile(path):
        return False
    layer = QgsVectorLayer(path, name, "ogr")
    if not layer.isValid():
        return False
    with contextlib.suppress(Exception):  # styling is a nicety
        _colour_by(layer, colour_field)
    QgsProject.instance().addMapLayer(layer, False)
    _group(subgroup).insertLayer(0, layer)
    return True


def _colour_by(layer, field: str) -> None:
    from qgis.core import QgsCategorizedSymbolRenderer, QgsRendererCategory, QgsSymbol
    from qgis.PyQt.QtGui import QColor

    idx = layer.fields().indexOf(field)
    if idx < 0:
        return
    colours = ["#e41a1c", "#377eb8", "#4daf4a", "#984ea3", "#ff7f00", "#a65628"]
    cats = []
    for i, value in enumerate(sorted(v for v in layer.uniqueValues(idx) if v is not None)):
        sym = QgsSymbol.defaultSymbol(layer.geometryType())
        sym.setColor(QColor(colours[i % len(colours)]))
        if hasattr(sym, "setSize"):
            sym.setSize(2.6)
        cats.append(QgsRendererCategory(value, sym, str(value)))
    if cats:
        layer.setRenderer(QgsCategorizedSymbolRenderer(field, cats))
