"""Annual land-system maps from CCDC features with one random forest (Paper 2).

The classifier (300 trees, 7 variables per split ≈ √43) is checked on the
held-out 30% of the training points (grouped split on ``grp``: all seasons of a
point fall on the same side), then retrained on all points and applied to
every season. A 3×3 majority filter removes isolated pixels and a common mask
keeps only pixels mapped in every season, so all maps cover the same area.
"""

from __future__ import annotations

from .. import config
from . import ccdc as ccdc_mod
from .hls import grid


def random_forest(trees: int = 300, vars_split: int = 7, seed: int = 42):
    import ee

    return ee.Classifier.smileRandomForest(numberOfTrees=trees, variablesPerSplit=vars_split,
                                           minLeafPopulation=1, bagFraction=0.632, seed=seed)


def held_out_check(table, trees: int = 300, vars_split: int = 7, seed: int = 42, codes=None):
    """Error matrices of the held-out points (all, full HLS, Landsat-only seasons)."""
    import ee

    codes = codes or config.class_codes()
    prop = config.CLASS_PROPERTY
    train = table.filter(ee.Filter.lt("grp", 0.7))
    valid = table.filter(ee.Filter.gte("grp", 0.7))
    clf = random_forest(trees, vars_split, seed).train(features=train, classProperty=prop,
                                                        inputProperties=ccdc_mod.FEATURE_NAMES)
    pred = valid.classify(clf)

    def em(fc):
        return fc.errorMatrix(prop, "classification", codes)

    return {"all": em(pred), "full_hls": em(pred.filter(ee.Filter.eq("sensor_mode", "ALL"))),
            "landsat_only": em(pred.filter(ee.Filter.eq("sensor_mode", "L30")))}


def annual_stack(table, ccdc_image, region, crs: str, years: list[int], trees: int = 300, vars_split: int = 7,
                 seed: int = 42, majority: bool = True):
    """One band ``ls_<year>`` per season, classified with the final model."""
    import ee

    g = grid(crs)
    clf = random_forest(trees, vars_split, seed).train(features=table, classProperty=config.CLASS_PROPERTY,
                                                        inputProperties=ccdc_mod.FEATURE_NAMES)
    maps = {}
    for y in years:
        c = ccdc_mod.features(ccdc_image, y).classify(clf).toByte().reproject(g)
        if majority:
            c = c.focal_mode(radius=1, kernelType="square", units="pixels").reproject(g)
        maps[y] = c.rename(f"ls_{y}").toByte()
    common = ee.Image(1)
    for y in years:
        common = common.And(maps[y].mask())
    return ee.Image.cat([maps[y].updateMask(common).clip(region) for y in years]).toByte()


def transition_counts(stack, region, crs: str, pairs: list[tuple[int, int]]):
    """Pixel counts of every from→to class pair for each interval (input of Intensity Analysis)."""
    import ee

    def table(a, b):
        code = stack.select(f"ls_{a}").multiply(10).add(stack.select(f"ls_{b}")).rename("code")
        hist = ee.Dictionary(code.reduceRegion(reducer=ee.Reducer.frequencyHistogram().unweighted(),
                                               geometry=region, crs=crs, crsTransform=[30, 0, 0, 0, -30, 0],
                                               maxPixels=1e10, tileScale=8).get("code"))

        def row(k):
            c = ee.Number.parse(k)
            n = ee.Number(hist.get(k))
            return ee.Feature(None, {"interval": f"{a}-{b}", "year_start": a, "year_end": b,
                                     "from_class": c.divide(10).floor(), "to_class": c.mod(10), "pixels": n,
                                     "area_km2": n.multiply(900).divide(1e6)})

        return ee.FeatureCollection(hist.keys().map(row))

    return ee.FeatureCollection([table(a, b) for a, b in pairs]).flatten()
