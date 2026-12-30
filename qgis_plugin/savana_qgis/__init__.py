"""Savana plugin for QGIS.

Runs the savana package (themes and numbered steps that follow the published
methods, and a GeoAgent-based AI assistant) from dock panels, using a
separate Python environment managed by the Setup panel.
"""


def classFactory(iface):  # noqa: N802 (QGIS-mandated name)
    from .savana_plugin import SavanaPlugin

    return SavanaPlugin(iface)
