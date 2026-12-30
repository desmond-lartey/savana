"""Class areas, conservative change and rain-use efficiency between epochs (Paper 1).

Conservative change needs four epochs: the first two must agree, the last
two must agree, and the first differs from the last. Change is then split by
the inter-annual variability of rain-use efficiency (RUE): a coefficient of
variation below 0.15 marks structural change, above it rainfall-driven change.
"""

from __future__ import annotations

from .. import config
from .features import rue


def class_areas(maps: dict[int, object], region, scale: float = 10, class_info: dict | None = None):
    """Feature collection of mapped area (km²) per class and year."""
    import ee

    names = ee.List(config.class_names(class_info))

    def rows(y):
        groups = ee.List(ee.Image.pixelArea().divide(1e6).addBands(maps[y].rename("cls")).reduceRegion(
            reducer=ee.Reducer.sum().group(groupField=1, groupName="cls"), geometry=region, scale=scale,
            maxPixels=1e10, tileScale=16).get("groups"))

        def row(g):
            g = ee.Dictionary(g)
            code = ee.Number(g.get("cls"))
            return ee.Feature(None, {"year": y, "class_code": code,
                                     "class_name": names.get(code.subtract(1)), "mapped_km2": g.get("sum")})

        return ee.FeatureCollection(groups.map(row))

    return ee.FeatureCollection([rows(y) for y in sorted(maps)]).flatten()


def change_layers(maps: dict[int, object], region, rue_cv_threshold: float = 0.15):
    """Conservative change, transitions and the RUE split for four epochs.

    Returns a dict of images: ``conservative``, ``raw``, ``transition``
    (from-class × 10 + to-class), ``rue_cv``, ``structural``, ``rainfall``, ``rue_stack``.
    """
    import ee

    years = sorted(maps)
    if len(years) != 4:
        raise ValueError("Conservative change needs exactly four epochs (two early, two late).")
    e0, e1, l0, l1 = (maps[y].rename("cls") for y in years)
    cons = e0.eq(e1).And(l0.eq(l1)).And(e0.neq(l1)).rename("conservative_change")
    raw = e0.neq(l1).rename("raw_change")
    transition = e0.multiply(10).add(l1).updateMask(cons).rename("transition")
    stack = ee.Image.cat([rue(y, region).rename(f"RUE_{y}") for y in years])
    cv = stack.reduce(ee.Reducer.stdDev()).divide(stack.reduce(ee.Reducer.mean())).rename("RUE_CV")
    return {
        "conservative": cons, "raw": raw, "transition": transition, "rue_cv": cv, "rue_stack": stack,
        "structural": cons.And(cv.lt(rue_cv_threshold)).rename("structural_change"),
        "rainfall": cons.And(cv.gte(rue_cv_threshold)).rename("rainfall_change"),
    }


def change_summary(layers: dict, region, scale: float = 10):
    """One-row feature collection with the change areas (km²) and mean RUE CV."""
    import ee

    def km2(mask):
        return ee.Image.pixelArea().divide(1e6).updateMask(mask).reduceRegion(
            reducer=ee.Reducer.sum(), geometry=region, scale=scale, maxPixels=1e10, tileScale=16).get("area")

    return ee.FeatureCollection([ee.Feature(None, {
        "reserve_km2": region.area(1).divide(1e6),
        "raw_change_km2": km2(layers["raw"]),
        "conservative_change_km2": km2(layers["conservative"]),
        "structural_change_km2": km2(layers["structural"]),
        "rainfall_change_km2": km2(layers["rainfall"]),
        "mean_RUE_CV": layers["rue_cv"].reduceRegion(reducer=ee.Reducer.mean(), geometry=region, scale=100,
                                                     maxPixels=1e9).get("RUE_CV"),
    })])


def transition_areas(layers: dict, region, scale: float = 10, class_info: dict | None = None):
    """Area (km²) of each conservative transition, largest first."""
    import ee

    names = ee.List(config.class_names(class_info))
    groups = ee.List(ee.Image.pixelArea().divide(1e6).addBands(layers["transition"]).reduceRegion(
        reducer=ee.Reducer.sum().group(groupField=1, groupName="transition"), geometry=region, scale=scale,
        maxPixels=1e10, tileScale=16).get("groups"))

    def row(g):
        g = ee.Dictionary(g)
        t = ee.Number(g.get("transition"))
        frm, to = t.divide(10).floor(), t.mod(10)
        return ee.Feature(None, {"transition": t, "from_class": names.get(frm.subtract(1)),
                                 "to_class": names.get(to.subtract(1)), "area_km2": g.get("sum")})

    return ee.FeatureCollection(groups.map(row)).sort("area_km2", False)


def rue_by_year(years: list[int], region):
    """Mean RUE and CHIRPS rainfall per year."""
    import ee

    def row(y):
        rain = (ee.ImageCollection(config.CHIRPS_DAILY).filterBounds(region)
                .filterDate(ee.Date.fromYMD(y, 1, 1), ee.Date.fromYMD(y + 1, 1, 1)).sum())
        return ee.Feature(None, {
            "year": y,
            "rue_mean": rue(y, region).reduceRegion(reducer=ee.Reducer.mean(), geometry=region, scale=100,
                                                    maxPixels=1e9).values().get(0),
            "rain_mm": rain.reduceRegion(reducer=ee.Reducer.mean(), geometry=region, scale=5000,
                                         maxPixels=1e9).values().get(0)})

    return ee.FeatureCollection([row(y) for y in years])
