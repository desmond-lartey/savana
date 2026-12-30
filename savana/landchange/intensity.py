"""Intensity Analysis and minimum hypothetical errors (pure pandas, no Earth Engine).

Intensity Analysis (Aldwaik & Pontius, 2012, Landscape and Urban Planning 106:
103–114) compares observed change with a uniform intensity at three levels:

* **interval**: annual change in an interval (S_t, % of the study area per
  year) against the uniform rate U over all intervals → *fast* or *slow*;
* **category**: annual gain (or loss) of each class as % of its own size at the
  end (or start) of the interval, against S_t → *active* or *dormant*;
* **transition**: how intensively a gaining class takes from each other class
  (R_tin against W_tn), and a losing class gives to each other class (Q_tmj
  against V_tm) → *targeted* or *avoided*.

The minimum hypothetical error (Aldwaik & Pontius, 2013, IJGIS 27: 1717–1739)
is the least map error that could have produced each deviation from uniform:
commission when the observed intensity is above uniform, omission when below.
Its *error intensity* (% of the observed change) is compared with the measured
commission or omission error of the maps: a result holds when the measured
error is smaller.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd


@dataclass
class IntervalMatrix:
    start: int
    end: int
    matrix: np.ndarray  # rows = class at start, columns = class at end (pixels)

    @property
    def years(self) -> int:
        return self.end - self.start


@dataclass
class IntensityResult:
    """The three levels as tables, with verdicts and minimum hypothetical errors."""

    interval: pd.DataFrame
    category: pd.DataFrame
    transition: pd.DataFrame

    def to_excel(self, path) -> None:
        with pd.ExcelWriter(path, engine="openpyxl") as xw:
            self.interval.round(4).to_excel(xw, sheet_name="interval", index=False)
            self.category.round(4).to_excel(xw, sheet_name="category", index=False)
            self.transition.round(4).to_excel(xw, sheet_name="transition", index=False)


def matrices_from_table(df: pd.DataFrame, codes: list[int]) -> list[IntervalMatrix]:
    """Transition matrices from a table with ``year_start, year_end, from_class, to_class, pixels``."""
    idx = {c: i for i, c in enumerate(codes)}
    out = []
    for (a, b), g in df.groupby(["year_start", "year_end"]):
        m = np.zeros((len(codes), len(codes)))
        for fr, to, px in zip(g["from_class"], g["to_class"], g["pixels"]):
            if int(fr) in idx and int(to) in idx:
                m[idx[int(fr)], idx[int(to)]] += float(px)
        out.append(IntervalMatrix(int(a), int(b), m))
    out.sort(key=lambda x: x.start)
    # keep only consecutive intervals (drop e.g. the whole-period table)
    chain, last = [], None
    for m in out:
        if last is None or m.start == last:
            chain.append(m)
            last = m.end
    return chain


def _error_intensity(observed: float, error: float, above: bool) -> float:
    if above:
        return 100 * error / observed if observed else 0.0
    return 100 * error / (observed + error) if (observed + error) else 0.0


def intensity_analysis(intervals: list[IntervalMatrix], names: list[str], pixel_km2: float = 0.0009
                       ) -> IntensityResult:
    """Intensity Analysis at the three levels, with minimum hypothetical errors."""
    span = intervals[-1].end - intervals[0].start
    total_change = sum(m.matrix.sum() - np.trace(m.matrix) for m in intervals)
    U = 100 * total_change / (intervals[0].matrix.sum() * span)
    iv_rows, cat_rows, tr_rows = [], [], []
    for m in intervals:
        M, d = m.matrix, m.years
        N = M.sum()
        label = f"{m.start}–{m.end}"
        change = N - np.trace(M)
        change_pct = 100 * change / N
        S = change_pct / d
        above = S > U
        err = abs(S - U) * d
        iv_rows.append({"interval": label, "years": d, "changed_km2": change * pixel_km2,
                        "change_pct": change_pct, "S_t": S, "U": U, "verdict": "fast" if above else "slow",
                        "error_type": "commission" if above else "omission", "error_pct_domain": err,
                        "error_intensity_pct": _error_intensity(change_pct, err, above)})
        start, end, stay = M.sum(1), M.sum(0), np.diag(M)
        for j, nm in enumerate(names):
            for kind, size, obs in (("gain", end[j], end[j] - stay[j]), ("loss", start[j], start[j] - stay[j])):
                inten = 100 * obs / d / size if size else 0.0
                up = inten > S
                e = size * d * abs(inten - S) / (100 - d * S)
                cat_rows.append({"interval": label, "class": nm, "kind": kind, "observed_km2": obs * pixel_km2,
                                 "annual_km2": obs * pixel_km2 / d, "intensity_pct": inten, "S_t": S,
                                 "verdict": "active" if up else "dormant",
                                 "error_type": "commission" if up else "omission",
                                 "error_km2": e * pixel_km2,
                                 "error_intensity_pct": _error_intensity(obs, e, up)})
        for k, focus in enumerate(names):
            W = 100 * (end[k] - M[k, k]) / d / (N - start[k]) if N - start[k] else 0.0
            V = 100 * (start[k] - M[k, k]) / d / (N - end[k]) if N - end[k] else 0.0
            for i, other in enumerate(names):
                if i == k:
                    continue
                R = 100 * M[i, k] / d / start[i] if start[i] else 0.0
                e = start[i] * d * abs(R - W) / (100 - d * W)
                tr_rows.append({"interval": label, "kind": "gain", "focus": focus, "other": other,
                                "observed_km2": M[i, k] * pixel_km2, "intensity_pct": R, "uniform_pct": W,
                                "verdict": "targeted" if R > W else "avoided",
                                "error_intensity_pct": _error_intensity(M[i, k], e, R > W)})
                Q = 100 * M[k, i] / d / end[i] if end[i] else 0.0
                e = end[i] * d * abs(Q - V) / (100 - d * V)
                tr_rows.append({"interval": label, "kind": "loss", "focus": focus, "other": other,
                                "observed_km2": M[k, i] * pixel_km2, "intensity_pct": Q, "uniform_pct": V,
                                "verdict": "targeted" if Q > V else "avoided",
                                "error_intensity_pct": _error_intensity(M[k, i], e, Q > V)})
    return IntensityResult(pd.DataFrame(iv_rows), pd.DataFrame(cat_rows), pd.DataFrame(tr_rows))


def compare_with_accuracy(category: pd.DataFrame, accuracy: dict, names: list[str]) -> pd.DataFrame:
    """Measured map error against the minimum hypothetical error of each category result.

    Gains are judged on the map at the end of the interval, losses on the map at
    the start; commission error is 100 − user's accuracy, omission error 100 −
    producer's accuracy.

    Args:
        accuracy: Year → :class:`savana.accuracy.AccuracyResult`.
    """
    rows = []
    for _, r in category.iterrows():
        a, b = (int(x) for x in r["interval"].split("–"))
        year = b if r["kind"] == "gain" else a
        if year not in accuracy:
            continue
        cls = accuracy[year].classes.reset_index(drop=True)
        c = cls.iloc[names.index(r["class"])]
        measured = c["commission_pct"] if r["error_type"] == "commission" else c["omission_pct"]
        rows.append({"interval": r["interval"], "result": f"{r['kind']} of {r['class']}", "verdict": r["verdict"],
                     "error_type": r["error_type"], "map_year": year,
                     "hypothetical_error_pct": r["error_intensity_pct"], "measured_error_pct": measured,
                     "result_holds": bool(measured < r["error_intensity_pct"])})
    return pd.DataFrame(rows)


def compare_runs(main: IntensityResult, other: IntensityResult) -> pd.DataFrame:
    """Do two runs (e.g. every clear image vs one image per 16 days) give the same verdicts?"""
    rows = []
    for (_, a), (_, b) in zip(main.interval.iterrows(), other.interval.iterrows()):
        rows.append({"level": "interval", "interval": a["interval"], "result": "change rate",
                     "main": a["verdict"], "other": b["verdict"], "agree": a["verdict"] == b["verdict"]})
    key = ["interval", "class", "kind"]
    m = main.category.merge(other.category, on=key, suffixes=("_main", "_other"))
    for _, r in m.iterrows():
        rows.append({"level": "category", "interval": r["interval"], "result": f"{r['kind']} of {r['class']}",
                     "main": r["verdict_main"], "other": r["verdict_other"],
                     "agree": r["verdict_main"] == r["verdict_other"]})
    key = ["interval", "kind", "focus", "other"]
    t = main.transition.merge(other.transition, on=key, suffixes=("_main", "_other"))
    t = t[(t["observed_km2_main"] > 0) | (t["observed_km2_other"] > 0)]
    for _, r in t.iterrows():
        rows.append({"level": "transition", "interval": r["interval"],
                     "result": f"{r['kind']} of {r['focus']} ({'from' if r['kind'] == 'gain' else 'to'} {r['other']})",
                     "main": r["verdict_main"], "other": r["verdict_other"],
                     "agree": r["verdict_main"] == r["verdict_other"]})
    return pd.DataFrame(rows)


def summary_text(res: IntensityResult) -> str:
    """Plain-language summary of the main findings."""
    lines = []
    iv = res.interval
    lines.append(f"Uniform annual change over the whole period: {iv['U'].iloc[0]:.2f}% of the area per year.")
    for _, r in iv.iterrows():
        lines.append(f"{r['interval']}: {r['changed_km2']:.1f} km² changed ({r['S_t']:.2f}%/yr) → {r['verdict']}.")
    for label, g in res.category.groupby("interval", sort=False):
        act = g[g["verdict"] == "active"]
        gains = ", ".join(f"{c} ({v:.1f}%)" for c, v in act[act["kind"] == "gain"][["class", "intensity_pct"]].values)
        losses = ", ".join(f"{c} ({v:.1f}%)" for c, v in act[act["kind"] == "loss"][["class", "intensity_pct"]].values)
        lines.append(f"{label}: active gains {gains or 'none'}; active losses {losses or 'none'}.")
    return "\n".join(lines)


def plot_interval(res: IntensityResult, path=None, title: str = ""):
    """Interval-level chart: annual change per interval against the uniform line."""
    import matplotlib.pyplot as plt

    iv = res.interval
    fig, ax = plt.subplots(figsize=(6, 3.2))
    ax.barh(iv["interval"], iv["S_t"], color="#7f7f7f", edgecolor="black")
    ax.axvline(iv["U"].iloc[0], color="#c00000", linestyle="--", label=f"uniform {iv['U'].iloc[0]:.2f}%")
    ax.set_xlabel("Annual change (% of study area)")
    ax.invert_yaxis()
    ax.legend(frameon=False)
    ax.set_title(title or "Interval level", loc="left")
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    fig.tight_layout()
    if path:
        fig.savefig(path, dpi=200)
    return fig


def plot_category(res: IntensityResult, interval: str, path=None):
    """Category-level chart for one interval: gain and loss intensities against S_t."""
    import matplotlib.pyplot as plt

    g = res.category[res.category["interval"] == interval]
    names = list(dict.fromkeys(g["class"]))
    y = np.arange(len(names))
    fig, ax = plt.subplots(figsize=(6.5, 0.45 * len(names) + 1.4))
    gain = g[g["kind"] == "gain"].set_index("class").reindex(names)["intensity_pct"]
    loss = g[g["kind"] == "loss"].set_index("class").reindex(names)["intensity_pct"]
    ax.barh(y - 0.2, gain, 0.4, color="#555555", label="gain")
    ax.barh(y + 0.2, loss, 0.4, color="white", edgecolor="black", label="loss")
    ax.axvline(g["S_t"].iloc[0], color="#c00000", linestyle="--", label=f"interval {g['S_t'].iloc[0]:.2f}%/yr")
    ax.set_yticks(y)
    ax.set_yticklabels(names)
    ax.invert_yaxis()
    ax.set_xlabel("Annual change (% of the class)")
    ax.set_title(f"Category level, {interval}", loc="left")
    ax.legend(frameon=False, fontsize=8)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    fig.tight_layout()
    if path:
        fig.savefig(path, dpi=200)
    return fig
