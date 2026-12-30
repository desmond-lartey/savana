"""Stratified random reference sample on Earth Engine (Paper 1 Script 2; Paper 2 Section 2.9).

Strata are the mapped classes of each sampled year. Points closer than
``exclude_m`` to the training points are not drawn, so the sample stays
independent of the classifier. Two copies are exported: FULL keeps the map
class (for the analysis, keep it private) and BLIND drops it (for the
interpreters). Every point gets an ID and, optionally, interpreter numbers,
with a share of points labelled twice to check agreement between interpreters.
"""

from __future__ import annotations


def strata_counts(maps: dict[int, object], region, scale: float):
    """Pixels per mapped class and year (needed for the area weights)."""
    import ee

    def rows(y):
        img = maps[y].rename("cls")
        hist = ee.Dictionary(img.reduceRegion(reducer=ee.Reducer.frequencyHistogram(), geometry=region,
                                              scale=scale, maxPixels=1e10, tileScale=8).get("cls"))
        return ee.FeatureCollection(hist.keys().map(
            lambda k: ee.Feature(None, {"year": y, "class_code": ee.Number.parse(k), "pixels": hist.get(k)})))

    return ee.FeatureCollection([rows(y) for y in sorted(maps)]).flatten()


def stratified_sample(maps: dict[int, object], region, scale: float, n_per_class: int = 50, seed: int = 2026,
                      exclude=None, exclude_m: float = 100, n_labellers: int = 0, double_every: int = 4,
                      projection=None):
    """Stratified random sample of the maps, with point IDs and interpreter numbers.

    Args:
        exclude: Feature collection (e.g. training points) to keep ``exclude_m`` away from.
        n_labellers: Number of interpreters to spread the points over (0 = none).
        double_every: Every n-th point gets a second, independent interpreter.
    """
    import ee

    allowed = None
    if exclude is not None:
        allowed = exclude.distance(searchRadius=exclude_m * 2, maxError=5).unmask(exclude_m * 10).gt(exclude_m)

    def per_year(y):
        img = maps[y].rename("map_class")
        if allowed is not None:
            img = img.updateMask(allowed)
        kw = dict(numPoints=n_per_class, classBand="map_class", region=region, seed=seed + y,
                  geometries=True, dropNulls=True, tileScale=8)
        if projection is not None:
            kw["projection"] = projection
        kw["scale"] = scale
        return img.stratifiedSample(**kw).map(lambda f: f.set("year", y))

    raw = ee.FeatureCollection([per_year(y) for y in sorted(maps)]).flatten().randomColumn("r", seed).sort("r")
    lst = raw.toList(raw.size())

    def make(i):
        i = ee.Number(i)
        f = ee.Feature(lst.get(i))
        xy = f.geometry().coordinates()
        props = {"point_id": ee.String("P").cat(i.add(1).format("%04d")), "year": f.get("year"),
                 "map_class": f.get("map_class"), "lon": xy.get(0), "lat": xy.get(1)}
        if n_labellers:
            props["labeller_1"] = i.mod(n_labellers).add(1)
            if n_labellers > 1 and double_every:
                # second interpreter: a fixed offset that is never the first one (7, as in Script 2)
                offset = 7 if 7 % n_labellers else 1
                props["labeller_2"] = ee.Number(ee.Algorithms.If(i.mod(double_every).eq(0),
                                                                 i.add(offset).mod(n_labellers).add(1), 0))
            else:
                props["labeller_2"] = 0
        return ee.Feature(f.geometry(), props)

    full = ee.FeatureCollection(ee.List.sequence(0, raw.size().subtract(1)).map(make))
    keep = ["point_id", "year", "lon", "lat"] + (["labeller_1", "labeller_2"] if n_labellers else [])
    return full, full.select(keep)
