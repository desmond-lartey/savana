"""Accuracy and area estimators for stratified random samples.

* :func:`olofsson`: the map that was sampled (strata = map classes);
  Olofsson et al. (2014), Remote Sensing of Environment 148: 42–57.
* :func:`stehman`: another map assessed with the same sample, where the map
  classes are not the strata; Stehman (2014), Int. J. Remote Sensing 35: 4923–4939.
  With strata equal to the map classes it gives the same numbers as :func:`olofsson`.

Both are pure NumPy/pandas: no Earth Engine needed.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd


@dataclass
class AccuracyResult:
    """Accuracy of one map.

    Attributes:
        overall: Overall accuracy (%), area-weighted.
        overall_ci95: Half-width of its 95% confidence interval (percentage points).
        n: Sample error matrix (rows = map class, columns = reference class).
        proportions: Estimated area proportions (same layout).
        classes: Per-class user's/producer's accuracy, errors and estimated areas.
    """

    overall: float
    overall_ci95: float
    n: np.ndarray
    proportions: np.ndarray
    classes: pd.DataFrame

    def summary(self) -> str:
        return f"overall accuracy {self.overall:.1f} ± {self.overall_ci95:.1f}% (n = {int(self.n.sum())})"


def _class_table(codes, names, n_map, map_area, ua, vua, pa, vpa, est, est_ci):
    return pd.DataFrame({
        "class_code": codes, "class": names, "n": n_map.astype(int), "map_area_km2": map_area,
        "users_pct": 100 * ua, "users_ci95": 196 * np.sqrt(vua),
        "producers_pct": 100 * pa, "producers_ci95": 196 * np.sqrt(vpa),
        "commission_pct": 100 * (1 - ua), "omission_pct": 100 * (1 - pa),
        "estimated_area_km2": est, "estimated_area_ci95_km2": est_ci,
    })


def olofsson(map_class, ref_class, stratum_pixels, codes=None, names=None, pixel_km2: float = 0.0009
             ) -> AccuracyResult:
    """Accuracy and area estimates of the sampled map (Olofsson et al., 2014).

    Args:
        map_class: Map class of each sample point (the stratum).
        ref_class: Reference (interpreted) class of each point.
        stratum_pixels: Mapped pixels per class, ordered like ``codes``.
        codes: Class codes (default 1..k from ``stratum_pixels``).
        names: Class names for the table.
        pixel_km2: Area of one pixel (0.0009 for 30 m, 0.0001 for 10 m).
    """
    N = np.asarray(stratum_pixels, float)
    k = len(N)
    codes = list(codes or range(1, k + 1))
    names = list(names or [str(c) for c in codes])
    idx = {c: i for i, c in enumerate(codes)}
    n = np.zeros((k, k))
    for mc, rc in zip(map_class, ref_class):
        if int(mc) in idx and int(rc) in idx:
            n[idx[int(mc)], idx[int(rc)]] += 1
    ni = n.sum(1)
    W = N / N.sum()
    with np.errstate(divide="ignore", invalid="ignore"):
        p = W[:, None] * n / ni[:, None]
        p = np.nan_to_num(p)
        ua = np.diag(n) / ni
        pj = p.sum(0)
        pa = np.diag(p) / pj
        oa = np.trace(p)
        dof = np.maximum(ni - 1, 1)
        v_oa = np.nansum(W ** 2 * ua * (1 - ua) / dof)
        v_ua = ua * (1 - ua) / dof
        Nj = (N[:, None] * n / ni[:, None])
        Nj = np.nan_to_num(Nj).sum(0)
        v_pa = np.zeros(k)
        for j in range(k):
            t1 = N[j] ** 2 * (1 - pa[j]) ** 2 * ua[j] * (1 - ua[j]) / dof[j]
            t2 = pa[j] ** 2 * sum(N[i] ** 2 * (n[i, j] / ni[i]) * (1 - n[i, j] / ni[i]) / dof[i]
                                  for i in range(k) if i != j and ni[i] > 0)
            v_pa[j] = (t1 + t2) / Nj[j] ** 2 if Nj[j] else np.nan
        se_p = np.sqrt([np.nansum(W ** 2 * (n[:, j] / ni) * (1 - n[:, j] / ni) / dof) for j in range(k)])
    area = N.sum() * pixel_km2
    cls = _class_table(codes, names, ni, N * pixel_km2, ua, v_ua, pa, v_pa, pj * area, 1.96 * se_p * area)
    return AccuracyResult(100 * oa, 196 * np.sqrt(v_oa), n.astype(int), p, cls)


def stehman(stratum, map_class, ref_class, stratum_pixels, map_pixels, codes=None, names=None,
            pixel_km2: float = 0.0009) -> AccuracyResult:
    """Accuracy of a map whose classes are not the sampling strata (Stehman, 2014).

    Args:
        stratum: Stratum of each point (class of the map that was sampled).
        map_class: Class of the assessed map at each point.
        ref_class: Reference class of each point.
        stratum_pixels: Pixels per stratum, ordered like ``codes``.
        map_pixels: Pixels per class of the assessed map (for the mapped-area column).
    """
    N = np.asarray(stratum_pixels, float)
    k = len(N)
    codes = list(codes or range(1, k + 1))
    names = list(names or [str(c) for c in codes])
    W = N / N.sum()
    st = np.asarray(stratum, int)
    mp = np.asarray(map_class, int)
    rf = np.asarray(ref_class, int)
    groups = [st == c for c in codes]

    def total(y):
        m = np.array([y[g].mean() if g.sum() else 0.0 for g in groups])
        v = np.array([y[g].var(ddof=1) / g.sum() if g.sum() > 1 else 0.0 for g in groups])
        return float(np.sum(W * m)), float(np.sum(W ** 2 * v))

    def ratio(y, x):
        tx = total(x)[0]
        if not tx:
            return np.nan, np.nan
        R = total(y)[0] / tx
        v = sum(W[h] ** 2 * (y[g] - R * x[g]).var(ddof=1) / g.sum() for h, g in enumerate(groups) if g.sum() > 1)
        return R, v / tx ** 2

    n = np.zeros((k, k))
    p = np.zeros((k, k))
    for i, ci in enumerate(codes):
        for j, cj in enumerate(codes):
            hit = ((mp == ci) & (rf == cj)).astype(float)
            n[i, j] = hit.sum()
            p[i, j] = total(hit)[0]
    oa, v_oa = total((mp == rf).astype(float))
    ua, v_ua, pa, v_pa, pj, v_pj = (np.zeros(k) for _ in range(6))
    for c, code in enumerate(codes):
        hit = ((mp == code) & (rf == code)).astype(float)
        ua[c], v_ua[c] = ratio(hit, (mp == code).astype(float))
        pa[c], v_pa[c] = ratio(hit, (rf == code).astype(float))
        pj[c], v_pj[c] = total((rf == code).astype(float))
    area = N.sum() * pixel_km2
    cls = _class_table(codes, names, n.sum(1), np.asarray(map_pixels, float) * pixel_km2, ua, v_ua, pa, v_pa,
                       pj * area, 1.96 * np.sqrt(v_pj) * area)
    return AccuracyResult(100 * oa, 196 * np.sqrt(v_oa), n.astype(int), p, cls)


def accuracy_tables(labels: pd.DataFrame, strata: pd.DataFrame, codes, names, pixel_km2: float,
                    map_col: str = "map_class", ref_col: str = "ref_class", year_col: str = "year"
                    ) -> dict[int, AccuracyResult]:
    """Olofsson estimates for every year of a labelled sample.

    Args:
        labels: One row per point with year, map class and reference class.
            Points with a reference class outside ``codes`` (e.g. 0 = cannot decide) are dropped.
        strata: Pixels per class and year, columns ``year``, ``class_code``, ``pixels``.
    """
    out = {}
    lab = labels[labels[ref_col].isin(codes)]
    for y, s in lab.groupby(year_col):
        cnt = strata[strata["year"] == y].set_index("class_code")["pixels"].reindex(codes).fillna(0).values
        out[int(y)] = olofsson(s[map_col], s[ref_col], cnt, codes, names, pixel_km2)
    return out


def sample_counts_accuracy(map_class, ref_class, codes=None, names=None) -> AccuracyResult:
    """Accuracy from the sample counts only, for reference points that are not a stratified random sample.

    Overall, user's and producer's accuracy are computed from the error matrix
    of the points as they are (each point counts once). The confidence interval
    of the overall accuracy assumes simple random sampling. No area estimates:
    without a known sampling design they would be biased.
    """
    codes = list(codes or sorted(set(map(int, map_class)) | set(map(int, ref_class))))
    names = list(names or [str(c) for c in codes])
    k = len(codes)
    idx = {c: i for i, c in enumerate(codes)}
    n = np.zeros((k, k))
    for mc, rc in zip(map_class, ref_class):
        if int(mc) in idx and int(rc) in idx:
            n[idx[int(mc)], idx[int(rc)]] += 1
    tot = n.sum()
    ni, nj = n.sum(1), n.sum(0)
    with np.errstate(divide="ignore", invalid="ignore"):
        oa = np.trace(n) / tot if tot else np.nan
        ua, pa = np.diag(n) / ni, np.diag(n) / nj
        v_oa = oa * (1 - oa) / max(tot - 1, 1)
        v_ua, v_pa = ua * (1 - ua) / np.maximum(ni - 1, 1), pa * (1 - pa) / np.maximum(nj - 1, 1)
    nan = np.full(k, np.nan)
    cls = _class_table(codes, names, ni, nan, ua, v_ua, pa, v_pa, nan, nan)
    return AccuracyResult(100 * oa, 196 * np.sqrt(v_oa), n.astype(int), n / tot if tot else n, cls)
