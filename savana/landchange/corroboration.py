"""Independent corroboration of mapped change (Paper 2, robustness test 2).

Question: is change on the maps also seen in data that were *not* used to make
them, and how often do those data show change where the maps say stable?

For each interval every pixel is put in one stratum, comparing two runs of the
maps (every clear image, and one clear image per 16 days):

====  ========================  =============================================
code  stratum                   meaning
====  ========================  =============================================
0     stable                    no change in either run (the control)
1     change_both               change in both runs
2     change_every_img          change only with every clear image
3     change_16day              change only with one clear image per 16 days
====  ========================  =============================================

Random points per stratum get independent evidence (dry season, start and end
of the interval): Dynamic World woody probability, Sentinel-1 VH backscatter,
Hansen tree-cover loss, and MODIS burned area (context only).

Analysis (pure pandas), as in Section 2.8 of Paper 2. Thresholds come from the
stable stratum. A continuous source (Dynamic World woody probability, Dynamic
World anthropogenic probability, Sentinel-1 VH) indicates change when its
interval difference falls below the 5th or above the 95th percentile of the
stable pixels; Hansen loss is the fourth indicator. A mapped change is
*corroborated* when at least 2 of these 4 indicators agree. Woody loss is
assessed separately: at least 2 of 3 of woody probability below the 10th
percentile, VH below the 10th percentile, and Hansen loss. The rate of the
stable stratum is the background (false-alarm) rate r_stable, that of
change_both the reference rate r_both. For stratum g the share of mapped change
supported is p_g = (r_g − r_stable)/(r_both − r_stable), bounded to 0–1, and the
corroborated change area is A_c = A_both + Σ p_g·A_g. 95% intervals come from
1000 bootstrap resamples within strata.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from .. import config

STRATA = ["stable", "change_both", "change_every_img", "change_16day"]
MISSING = -9999


# ---------------------------------------------------------------- Earth Engine
def _dry(y):
    import ee

    return ee.Date.fromYMD(y, 12, 1), ee.Date.fromYMD(y + 1, 4, 1)


def _to30(img, proj):
    import ee

    return img.reduceResolution(reducer=ee.Reducer.mean(), maxPixels=64).reproject(proj)


def evidence(a: int, b: int, region, proj, s1_pass: str = "DESCENDING", hansen_last: int = 2024):
    """Independent evidence image for interval a→b on the 30 m map grid."""
    import ee

    def dynamic_world(y):
        s, e = _dry(y)
        col = ee.ImageCollection(config.DYNAMIC_WORLD).filterBounds(region).filterDate(s, e)
        p = col.select(["trees", "shrub_and_scrub", "grass", "crops", "built", "bare", "water",
                        "flooded_vegetation"]).mean()
        out = ee.Image.cat([p.select("trees").add(p.select("shrub_and_scrub")).rename("woody"),
                            p.select("crops").add(p.select("built")).add(p.select("bare")).rename("anthro"),
                            p.select("grass").rename("grass"),
                            p.select("water").add(p.select("flooded_vegetation")).rename("wet")])
        return _to30(out, proj).addBands(col.select("trees").count().reproject(proj).rename("n"))

    def sentinel1(y):
        s, e = _dry(y)
        col = (ee.ImageCollection(config.SENTINEL1_GRD).filterBounds(region).filterDate(s, e)
               .filter(ee.Filter.eq("instrumentMode", "IW"))
               .filter(ee.Filter.eq("orbitProperties_pass", s1_pass))
               .filter(ee.Filter.listContains("transmitterReceiverPolarisation", "VH"))
               .filter(ee.Filter.listContains("transmitterReceiverPolarisation", "VV")))
        return _to30(col.select(["VV", "VH"]).median(), proj).addBands(
            col.select("VH").count().reproject(proj).rename("n"))

    gfc = ee.Image(config.HANSEN_GFC)
    burn = ee.ImageCollection(config.MODIS_BURNED_AREA).select("BurnDate")

    def burned_months(s, e):
        return burn.filterDate(s, e).map(lambda i: i.gt(0).unmask(0)).sum().unmask(0).reproject(proj)

    def season(y):
        return ee.Date.fromYMD(y, 4, 1)

    dwa, dwb, s1a, s1b = dynamic_world(a), dynamic_world(b), sentinel1(a), sentinel1(b)
    ly = gfc.select("lossyear")
    loss = ly.gte(a + 1 - 2000).And(ly.lte(min(b, hansen_last) - 2000)).unmask(0)
    ev = ee.Image.cat([
        dwa.select("woody").rename("dw_woody_a"), dwb.select("woody").rename("dw_woody_b"),
        dwa.select("anthro").rename("dw_anthro_a"), dwb.select("anthro").rename("dw_anthro_b"),
        dwa.select("grass").rename("dw_grass_a"), dwb.select("grass").rename("dw_grass_b"),
        dwa.select("wet").rename("dw_wet_a"), dwb.select("wet").rename("dw_wet_b"),
        dwa.select("n").rename("dw_n_a"), dwb.select("n").rename("dw_n_b"),
        s1a.select("VH").rename("s1_vh_a"), s1b.select("VH").rename("s1_vh_b"),
        s1a.select("VV").rename("s1_vv_a"), s1b.select("VV").rename("s1_vv_b"),
        s1a.select("n").rename("s1_n_a"), s1b.select("n").rename("s1_n_b"),
        loss.reproject(proj).rename("hansen_loss"),
        gfc.select("treecover2000").reproject(proj).rename("hansen_tc2000"),
        burned_months(season(a), season(b + 1)).rename("burn_months"),
        burned_months(season(a), season(a + 1)).gt(0).rename("burned_start_season"),
        burned_months(season(b), season(b + 1)).gt(0).rename("burned_end_season"),
    ]).toFloat()
    return ev.unmask(MISSING)


def strata_image(every, thin16, a: int, b: int, region):
    """Stratum code 0–3 of every pixel for interval a→b."""
    import ee

    ea, eb = every.select(f"ls_{a}"), every.select(f"ls_{b}")
    ta, tb = thin16.select(f"ls_{a}"), thin16.select(f"ls_{b}")
    che, cht = ea.neq(eb), ta.neq(tb)
    return (ee.Image(0).where(che.And(cht), 1).where(che.And(cht.Not()), 2).where(che.Not().And(cht), 3)
            .rename("stratum").toByte().updateMask(ea.mask().And(ta.mask())).clip(region))


def sample(every, thin16, a: int, b: int, region, proj, points_per_stratum: int = 1500, seed: int = 42):
    """Stratified random points with the mapped classes and all evidence values."""
    import ee

    st = strata_image(every, thin16, a, b, region)
    stack = (st.addBands(every.select(f"ls_{a}").rename("from_every")).addBands(every.select(f"ls_{b}").rename("to_every"))
             .addBands(thin16.select(f"ls_{a}").rename("from_16day")).addBands(thin16.select(f"ls_{b}").rename("to_16day"))
             .addBands(evidence(a, b, region, proj)))
    pts = stack.stratifiedSample(numPoints=points_per_stratum, classBand="stratum", classValues=[0, 1, 2, 3],
                                 classPoints=[points_per_stratum] * 4, region=region, projection=proj, scale=30,
                                 seed=seed + a, geometries=True, tileScale=16)

    def tag(f):
        xy = f.geometry().coordinates()
        return f.set({"interval": f"{a}-{b}", "year_start": a, "year_end": b, "lon": xy.get(0), "lat": xy.get(1),
                      "stratum_name": ee.List(STRATA).get(f.get("stratum"))})

    return pts.map(tag)


def strata_areas(every, thin16, a: int, b: int, region, crs: str):
    """Area (km²) of each stratum."""
    import ee

    st = strata_image(every, thin16, a, b, region)
    hist = ee.Dictionary(st.reduceRegion(reducer=ee.Reducer.frequencyHistogram().unweighted(), geometry=region,
                                         crs=crs, crsTransform=[30, 0, 0, 0, -30, 0], maxPixels=1e10,
                                         tileScale=8).get("stratum"))
    return ee.FeatureCollection(hist.keys().map(lambda k: ee.Feature(None, {
        "stratum": ee.Number.parse(k), "area_km2": ee.Number(hist.get(k)).multiply(900).divide(1e6)})))


# -------------------------------------------------------------------- analysis
@dataclass
class CorroborationResult:
    table: pd.DataFrame
    thresholds: dict
    rates: pd.DataFrame


def add_evidence(d: pd.DataFrame, change_quantile: float = 0.05, loss_quantile: float = 0.10,
                 min_sources: int = 2) -> dict:
    """Flag evidence per source, calibrated on the stable stratum; adds columns in place.

    ``corroborated``: at least ``min_sources`` of 4 indicators (DW woody, DW anthropogenic,
    S1 VH beyond the 5th/95th percentile of stable pixels; Hansen loss).
    ``woody_loss``: at least 2 of 3 (DW woody and VH below the 10th percentile; Hansen loss).
    """
    st = d[d["stratum"] == 0]
    thr = {}
    for c in ("dW", "dA", "dVH"):
        lo, hi = st[c].quantile(change_quantile), st[c].quantile(1 - change_quantile)
        thr[c] = (float(lo), float(hi))
        d[f"ev_{c}"] = (d[c] < lo) | (d[c] > hi)
    d["ev_hansen"] = d["hansen_loss"] == 1
    d["n_indicators"] = d[["ev_dW", "ev_dA", "ev_dVH", "ev_hansen"]].sum(axis=1)
    d["corroborated"] = d["n_indicators"] >= min_sources
    w, v = st["dW"].quantile(loss_quantile), st["dVH"].quantile(loss_quantile)
    thr["woody_loss"] = {"dW": float(w), "dVH": float(v)}
    d["woody_loss"] = ((d["dW"] < w).astype(int) + (d["dVH"] < v).astype(int) + d["ev_hansen"].astype(int)) >= 2
    return thr


def prepare(samples: pd.DataFrame) -> pd.DataFrame:
    """Drop points without Dynamic World or Sentinel-1 data and add the change columns."""
    need = ["dw_woody_a", "dw_woody_b", "s1_vh_a", "s1_vh_b"]
    d = samples[(samples[need] != MISSING).all(axis=1)].copy()
    d["dW"] = d["dw_woody_b"] - d["dw_woody_a"]
    d["dVH"] = d["s1_vh_b"] - d["s1_vh_a"]
    d["dA"] = d["dw_anthro_b"] - d["dw_anthro_a"]
    return d


def _adjusted(d, areas, col):
    r = d.groupby("stratum")[col].mean()
    base, both = r.get(0, np.nan), r.get(1, np.nan)
    p = {g: float(np.clip((r.get(g, np.nan) - base) / (both - base), 0, 1)) for g in (2, 3)}
    every = areas.get(1, 0) + areas.get(2, 0)
    adj_every = areas.get(1, 0) + p[2] * areas.get(2, 0)
    adj_all = adj_every + p[3] * areas.get(3, 0)
    return r, p, every, adj_every, adj_all


def analyse(samples: dict[str, pd.DataFrame], areas: dict[str, pd.Series], change_quantile: float = 0.05,
            loss_quantile: float = 0.10, min_sources: int = 2, n_boot: int = 1000, seed: int = 42
            ) -> CorroborationResult:
    """Corroboration rates and corroborated change area per interval.

    Args:
        samples: Interval label → exported sample table.
        areas: Interval label → stratum code → area (km²).
    """
    rng = np.random.default_rng(seed)
    rows, thresholds, rate_rows = [], {}, []
    for iv, raw in samples.items():
        d = prepare(raw)
        thresholds[iv] = add_evidence(d, change_quantile, loss_quantile, min_sources)
        a = areas[iv]
        for col, rule in (("corroborated", f"change: >= {min_sources} of 4 indicators"),
                          ("woody_loss", "woody loss: >= 2 of 3 indicators")):
            r, p, every, ae, aa = _adjusted(d, a, col)
            boots = []
            for _ in range(n_boot):
                bs = pd.concat([g.sample(len(g), replace=True, random_state=int(rng.integers(1e9)))
                                for _, g in d.groupby("stratum")])
                boots.append(_adjusted(bs, a, col)[3])
            lo, hi = np.nanpercentile(boots, [2.5, 97.5])
            rows.append({"interval": iv, "rule": rule,
                         "stable_rate_pct": 100 * r.get(0, np.nan), "both_rate_pct": 100 * r.get(1, np.nan),
                         "every_only_rate_pct": 100 * r.get(2, np.nan), "d16_only_rate_pct": 100 * r.get(3, np.nan),
                         "share_supported_every_only_pct": 100 * p[2], "share_supported_16day_only_pct": 100 * p[3],
                         "mapped_every_km2": every, "mapped_16day_km2": a.get(1, 0) + a.get(3, 0),
                         "corroborated_km2": ae, "ci95_low_km2": lo, "ci95_high_km2": hi,
                         "corroborated_incl_16day_only_km2": aa})
            if col == "corroborated":
                for g, name in enumerate(STRATA):
                    rate_rows.append({"interval": iv, "stratum": name, "n": int((d["stratum"] == g).sum()),
                                      "rate_pct": 100 * r.get(g, np.nan)})
    return CorroborationResult(pd.DataFrame(rows), thresholds, pd.DataFrame(rate_rows))
