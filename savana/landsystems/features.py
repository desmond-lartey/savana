"""Classifier inputs: AlphaEarth embeddings and 14 phenology bands (Paper 1).

Sentinel-2 is the harmonized top-of-atmosphere collection masked with Cloud
Score+ (``cs >= 0.60``). Seasonal composites fall back to a wider window when
the main window has no clear data.
"""

from __future__ import annotations

from .. import config

BANDS = ["B2", "B3", "B4", "B8", "B11", "B12"]
PHENOLOGY_BANDS = ["NDVI_dry", "NDMI_dry", "NDVI_amp", "NDMI", "NDBI", "NDVI", "NDVI_wet", "NDMI_wet",
                   "NDVI_p10", "NDMI_p10", "NDVI_p90", "NDMI_p90", "NDVI_p_amp", "RUE"]


def s2(region, start, end, cs_min: float = 0.60):
    """Cloud Score+ masked Sentinel-2 images (six bands) for a date range."""
    import ee

    csp = ee.ImageCollection(config.CLOUD_SCORE_PLUS)
    return (ee.ImageCollection(config.S2_TOA).filterBounds(region).filterDate(start, end)
            .linkCollection(csp, ["cs"])
            .map(lambda i: i.updateMask(i.select("cs").gte(cs_min)).select(BANDS)))


def composite(region, start, end, fallback_start, fallback_end, cs_min: float = 0.60):
    """Median of the main window, gaps filled from a wider window."""
    return s2(region, start, end, cs_min).median().unmask(s2(region, fallback_start, fallback_end, cs_min).median())


def embedding(year: int, region):
    """AlphaEarth annual satellite embedding (64 bands) of ``year``."""
    import ee

    return (ee.ImageCollection(config.EMBEDDINGS).filterBounds(region)
            .filterDate(ee.Date.fromYMD(year, 1, 1), ee.Date.fromYMD(year + 1, 1, 1)).mosaic().clip(region))


def _nd(img, a, b, name):
    return img.normalizedDifference([a, b]).rename(name)


def rue(year: int, region, cs_min: float = 0.60):
    """Rain-use efficiency: integrated monthly NDVI (×30) scaled to 12 months ÷ CHIRPS rainfall.

    Months without clear Sentinel-2 data are left out and the sum is rescaled
    by the number of valid months, which removes the bias at tile edges.
    """
    import ee

    rain = (ee.ImageCollection(config.CHIRPS_DAILY).filterBounds(region)
            .filterDate(ee.Date.fromYMD(year, 1, 1), ee.Date.fromYMD(year + 1, 1, 1)).sum().clip(region))

    def month(m):
        start = ee.Date.fromYMD(year, m, 1)
        col = s2(region, start, start.advance(1, "month"), cs_min)
        return ee.Image(ee.Algorithms.If(
            col.size().gt(0),
            col.median().normalizedDifference(["B8", "B4"]).rename("NDVI").multiply(30),
            ee.Image.constant(0).rename("NDVI").selfMask())).toFloat()

    monthly = ee.ImageCollection(ee.List.sequence(1, 12).map(month))
    return monthly.sum().divide(monthly.count()).multiply(12).divide(rain.add(1)).rename("RUE")


def phenology(year: int, region, cs_min: float = 0.60):
    """The 14 phenology bands of Paper 1 for one year."""
    import ee

    d = ee.Date.fromYMD
    dry = composite(region, d(year, 3, 1), d(year, 5, 15), d(year, 2, 1), d(year, 6, 15), cs_min)
    wet = composite(region, d(year, 5, 1), d(year, 7, 15), d(year, 4, 1), d(year, 8, 15), cs_min)
    annual = s2(region, d(year, 1, 1), d(year + 1, 1, 1), cs_min)
    med = annual.median()
    p10 = annual.reduce(ee.Reducer.percentile([10])).rename(BANDS)
    p90 = annual.reduce(ee.Reducer.percentile([90])).rename(BANDS)
    nvd, nvw = _nd(dry, "B8", "B4", "NDVI_dry"), _nd(wet, "B8", "B4", "NDVI_wet")
    n10, n90 = _nd(p10, "B8", "B4", "NDVI_p10"), _nd(p90, "B8", "B4", "NDVI_p90")
    return ee.Image.cat([
        nvd, _nd(dry, "B8", "B11", "NDMI_dry"), nvw.subtract(nvd).rename("NDVI_amp"),
        _nd(med, "B8", "B11", "NDMI"), _nd(med, "B11", "B8", "NDBI"), _nd(med, "B8", "B4", "NDVI"), nvw,
        _nd(wet, "B8", "B11", "NDMI_wet"), n10, _nd(p10, "B8", "B11", "NDMI_p10"), n90,
        _nd(p90, "B8", "B11", "NDMI_p90"), n90.subtract(n10).rename("NDVI_p_amp"), rue(year, region, cs_min),
    ]).toFloat().clip(region)


def features(year: int, region, use_phenology: bool = True, cs_min: float = 0.60):
    """Classifier input stack: embeddings (64) + phenology (14)."""
    emb = embedding(year, region)
    return emb.addBands(phenology(year, region, cs_min)) if use_phenology else emb
