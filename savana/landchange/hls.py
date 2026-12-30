"""HLS v2.0 pre-processing: the same five bands and three indices for every image.

Blue and coastal bands are left out because HLS harmonises them least well;
Sentinel-2 red-edge is left out because Landsat lacks it. Pixels flagged by
Fmask as cloud, cloud-adjacent, shadow, snow or high aerosol are removed;
water is kept as part of the landscape.
"""

from __future__ import annotations

from .. import config

HLS_BANDS = ["GREEN", "RED", "NIR", "SWIR1", "SWIR2"]
CCDC_BANDS = HLS_BANDS + ["NDVI", "NDMI", "NBR"]


def grid(crs: str):
    """The fixed 30 m HLS grid in ``crs``."""
    import ee

    return ee.Projection(crs, [30, 0, 0, 0, -30, 0])


def quality_mask(img):
    """True where the pixel is clear (Fmask bits 1–4 off, aerosol not high)."""
    fm = img.select("Fmask").toInt()
    bad = (fm.bitwiseAnd(1 << 1).neq(0).Or(fm.bitwiseAnd(1 << 2).neq(0))
           .Or(fm.bitwiseAnd(1 << 3).neq(0)).Or(fm.bitwiseAnd(1 << 4).neq(0))
           .Or(fm.rightShift(6).bitwiseAnd(3).eq(3)))
    return bad.Not()


def add_indices(img):
    import ee

    refl = img.select(HLS_BANDS)
    valid = refl.reduce(ee.Reducer.min()).gt(-0.05).And(refl.reduce(ee.Reducer.max()).lt(1.5))
    refl = refl.updateMask(valid)
    return ee.Image(refl
                    .addBands(refl.normalizedDifference(["NIR", "RED"]).rename("NDVI"))
                    .addBands(refl.normalizedDifference(["NIR", "SWIR1"]).rename("NDMI"))
                    .addBands(refl.normalizedDifference(["NIR", "SWIR2"]).rename("NBR"))
                    .copyProperties(img, ["system:time_start"]))


def _prep(bands):
    import ee

    def fn(img):
        out = img.select(bands, HLS_BANDS).updateMask(quality_mask(img)).toFloat()
        return add_indices(ee.Image(out.copyProperties(img, ["system:time_start"])))

    return fn


def collection(region, start, end, mode: str = "ALL", max_scene_cloud: float = 90):
    """Masked HLS images: Landsat + Sentinel-2 (``ALL``) or Landsat only (``L30``)."""
    import ee

    l30 = (ee.ImageCollection(config.HLS_L30).filterBounds(region)
           .filter(ee.Filter.lt("CLOUD_COVERAGE", max_scene_cloud)).filterDate(start, end)
           .map(_prep(["B3", "B4", "B5", "B6", "B7"])))
    if mode == "L30":
        return l30
    s30 = (ee.ImageCollection(config.HLS_S30).filterBounds(region)
           .filter(ee.Filter.lt("CLOUD_COVERAGE", max_scene_cloud)).filterDate(start, end)
           .map(_prep(["B3", "B4", "B8A", "B11", "B12"])))
    return l30.merge(s30)


def thinned(region, start: str, end: str, days: int, mode: str = "ALL"):
    """At most one observation per pixel per ``days`` (robustness test; 16 = Landsat 8 revisit).

    Within each window the earliest clear observation is kept.
    """
    import ee

    s = ee.Date(start)
    n = ee.Date(end).difference(s, "day").divide(days).floor()

    def window(i):
        s0 = s.advance(ee.Number(i).multiply(days), "day")
        col = collection(region, s0, s0.advance(days, "day"), mode).select(CCDC_BANDS).sort("system:time_start", False)
        return col.mosaic().set({"system:time_start": s0.advance(days / 2, "day").millis(), "n": col.size()})

    return ee.ImageCollection(ee.List.sequence(0, n.subtract(1)).map(window)).filter(ee.Filter.gt("n", 0))
