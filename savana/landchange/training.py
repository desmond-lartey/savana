"""Training data for the HLS classifier: stable, pure labels from 10 m land-system maps.

A 30 m HLS cell becomes a candidate label when all 10 m map cells inside it have
the same class ("pure") and that class is the same in every label year
("stable"). Points are then drawn per class and the CCDC features of the
training seasons are read at them, plus Landsat-only copies of some seasons so
the classifier also learns the sparse 2013–2015 observation regime.

The label maps can be any 10 m land-system maps of the study area, e.g. the
maps of the land-systems theme (Paper 1).
"""

from __future__ import annotations

from .. import config
from . import ccdc as ccdc_mod
from .hls import grid


def label_at_30m(label_map, crs: str):
    """10 m map → 30 m grid: modal class (``mode``) and number of distinct classes (``ndist``)."""
    import ee

    m10 = label_map.select(0).toInt().setDefaultProjection(ee.Projection(crs).atScale(10)).rename("cls")
    g = grid(crs)
    mode = m10.reduceResolution(reducer=ee.Reducer.mode().unweighted(), maxPixels=64).reproject(g).rename("mode")
    ndist = m10.reduceResolution(reducer=ee.Reducer.countDistinct().unweighted(), maxPixels=64).reproject(g)
    return mode.addBands(ndist.rename("ndist"))


def stable_labels(label_maps: dict[int, object], region, crs: str):
    """Labels pure in every year and of the same class in every year."""
    import ee

    years = sorted(label_maps)
    at30 = {y: label_at_30m(label_maps[y], crs) for y in years}
    ref = at30[years[0]].select("mode")
    ok = ee.Image(1)
    for y in years:
        ok = ok.And(at30[y].select("ndist").eq(1)).And(at30[y].select("mode").eq(ref))
    return ref.updateMask(ok).rename(config.CLASS_PROPERTY).toInt().clip(region)


def reference_points(labels, region, crs: str, points_per_class: int = 200, seed: int = 42,
                     exclude=None, exclude_m: float = 100):
    """Stratified training points with a random ``grp`` value for the grouped 70/30 split."""
    if exclude is not None:
        allowed = exclude.distance(searchRadius=exclude_m * 2, maxError=5).unmask(exclude_m * 10).gt(exclude_m)
        labels = labels.updateMask(allowed)
    return labels.stratifiedSample(numPoints=points_per_class, classBand=config.CLASS_PROPERTY, region=region,
                                   projection=grid(crs), scale=30, seed=seed, geometries=True,
                                   tileScale=16).randomColumn("grp", seed)


def training_table(points, ccdc_image, region, crs: str, train_years: list[int], l30_ccdc=None,
                   l30_years: list[int] | None = None):
    """CCDC features of the training seasons at the points (+ Landsat-only augmentation)."""
    import ee

    prop = config.CLASS_PROPERTY
    pts = points.select([prop, "grp"])
    g = grid(crs)

    def extract(img, y, mode):
        return ccdc_mod.features(img, y).sampleRegions(
            collection=pts, properties=[prop, "grp"], scale=30, projection=g, tileScale=16, geometries=True
        ).map(lambda f: f.set({"year": y, "sensor_mode": mode}))

    parts = [extract(ccdc_image, y, "ALL") for y in train_years]
    if l30_ccdc is not None:
        parts += [extract(l30_ccdc, y, "L30") for y in (l30_years or [])]
    return ee.FeatureCollection(parts).flatten().filter(ee.Filter.notNull(ccdc_mod.FEATURE_NAMES))
