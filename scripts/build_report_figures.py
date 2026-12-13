"""Build report figures from saved spot experiments; no model fitting or reruns.

Run from the repository root: python3 scripts/build_report_figures.py
"""

import csv
import hashlib
import json
import os
from pathlib import Path
from statistics import median
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("MPLCONFIGDIR", str(ROOT / ".matplotlib"))

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from finmath.btc_comparison import lag_correlation, log_returns, percentile
from finmath.btc_data import load_daily


def build():
    source = ROOT / "output/spot_validation"
    output = ROOT / "docs/figures"
    output.mkdir(parents=True, exist_ok=True)
    manifest = json.loads((source / "manifest.json").read_text())
    acfs = json.loads((source / "autocorrelations.json").read_text())
    real = json.loads((source / "real_metrics.json").read_text())
    with (source / "replications.csv").open(newline="") as stream:
        rows = list(csv.DictReader(stream))
    data, _ = load_daily(ROOT / "data/btcusdt_daily")
    returns = log_returns(tuple(row["close"] for row in data))
    lags = list(range(1, 41))
    real_acf = [lag_correlation(returns, lag) for lag in lags]
    profiles = ("legacy", "smooth_news")
    labels = ("Legacy", "News + smooth trend")
    colors = ("#667085", "#087f8c")

    for name in profiles:
        assert len(acfs[name]) == 30
        assert {int(r["seed"]) for r in rows if r["profile"] == name} == set(manifest["seeds"])
        cfg = manifest["configs"][name]
        assert (cfg["steps"], cfg["burn_in"]) == (1760, 300), "Report caption assumes this run length"
    assert manifest["seeds"] == list(range(101, 131)), "Report caption assumes seeds 101–130"
    assert len(returns) == 1460, "Report caption assumes the complete BTCUSDT period"

    with plt.rc_context({"font.size": 10, "axes.spines.top": False,
                         "axes.spines.right": False, "savefig.dpi": 220}):
        fig, axes = plt.subplots(1, 2, figsize=(11.5, 4.7), constrained_layout=True)
        for name, label, color in zip(profiles, labels, colors):
            columns = list(zip(*acfs[name]))
            valid = [[v for v in column if v is not None] for column in columns]
            medians = [median(column) for column in valid]
            low = [percentile(column, 0.05) for column in valid]
            high = [percentile(column, 0.95) for column in valid]
            axes[0].plot(lags, medians, color=color, lw=1.8, label=label + ": median")
            axes[0].fill_between(lags, low, high, color=color, alpha=0.12)
        axes[0].plot(lags, real_acf, color="#c2413b", lw=1.4, label="BTCUSDT")
        axes[0].axhline(0, color="#555555", lw=0.7)
        axes[0].set(title="(a) Return autocorrelation", xlabel="Lag (daily intervals)",
                    ylabel="Pearson correlation", xlim=(1, 40))
        axes[0].legend(fontsize=8, loc="upper right")

        for x, name, label, color in zip((1, 2), profiles, labels, colors):
            values = [float(r["pearson_kurtosis"]) for r in rows if r["profile"] == name]
            assert len(values) == 30
            bp = axes[1].boxplot([values], positions=[x], widths=0.42, whis=1.5,
                                 patch_artist=True, showfliers=False,
                                 medianprops=dict(color="#111111", linewidth=1.7))
            bp["boxes"][0].set(facecolor=color, alpha=0.18)
            # Deterministic horizontal offsets show all runs, including outliers.
            offsets = [0.11 * ((i * 13) % 29 / 28 - 0.5) for i in range(len(values))]
            axes[1].scatter([x + dx for dx in offsets], values, s=15,
                             color=color, alpha=0.7, zorder=3)
        axes[1].axhline(real["pearson_kurtosis"], color="#c2413b", lw=1.4, ls="--",
                        label=f"BTCUSDT: {real['pearson_kurtosis']:.2f}")
        axes[1].axhline(3, color="#888888", lw=0.9, ls=":", label="Normal: 3")
        axes[1].set(title="(b) Return-distribution kurtosis", ylabel="Pearson kurtosis",
                    xticks=[1, 2], xticklabels=labels, xlim=(0.5, 2.5))
        axes[1].legend(fontsize=8, loc="upper left")
        for ax in axes:
            ax.grid(axis="y", alpha=0.2)
        fig.suptitle("BTCUSDT and spot-only simulations: remaining empirical gaps", fontsize=12)
        fig.savefig(output / "btc_return_diagnostics.png")
        plt.close(fig)

    inputs = [source / name for name in ("manifest.json", "autocorrelations.json",
                                         "replications.csv", "real_metrics.json")]
    inputs += [ROOT / "data/btcusdt_daily/btcusdt_daily.csv",
               ROOT / "data/btcusdt_daily/manifest.json", Path(__file__)]
    details = dict(
        purpose="Report-only visualisation of saved experiments; no calibration or hypothesis tests",
        figure="btc_return_diagnostics.png", profiles=list(profiles), seeds=manifest["seeds"],
        steps=1760, burn_in=300, retained_returns=1460,
        empirical_instrument="Binance spot BTCUSDT", empirical_period=["2022-01-01", "2025-12-31"],
        acf_bands="Pointwise between-run 5th–95th percentiles; not confidence intervals",
        kurtosis_boxes="Median, quartiles, 1.5-IQR whiskers; all 30 run values overlaid",
        source_sha256={str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest()
                       for p in inputs},
    )
    (output / "manifest.json").write_text(json.dumps(details, indent=2), encoding="utf-8")
    print(output / "btc_return_diagnostics.png")


if __name__ == "__main__":
    build()
