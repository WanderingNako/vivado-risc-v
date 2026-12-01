#!/usr/bin/env python3
"""Plot the BOOM and Rocket Chip comparisons from the two synthesis CSVs."""

import csv
import math
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
from matplotlib.ticker import FuncFormatter, MultipleLocator

HERE = Path(__file__).resolve().parent
LABELS = {
    "boom_core": "BOOM Core",
    "boom_tile": "BOOM Tile",
    "boom_ifpu": "BOOM IFPU",
    "boom_fpu": "BOOM FPU",
    "boom_fpu_exe": "BOOM FPU Exec.",
    "boom_divsqrt": "BOOM Div/Sqrt",
    "rocket_int_to_fp": "Rocket IntToFP",
    "rocket_fma_f32": "Rocket FMA f32",
    "rocket_fma_f64": "Rocket FMA f64",
    "rocket_muladd_pipe_f32": "Rocket MulAdd f32",
    "rocket_muladd_pipe_f64": "Rocket MulAdd f64",
    "rocket_fp_to_fp": "Rocket FPToFP",
    "rocket_fp_to_int": "Rocket FPToInt",
}
METRICS = (
    ("luts", "LUT count", 4000, True),
    ("registers", "Register count", 1000, True),
    ("dsps", "DSP count", 16, False),
    ("delay_ns", "Critical-path delay (ns)", 4, False),
)
STYLES = (
    {"label": "Baseline (RecFN)", "color": "#2C6E9B", "edgecolor": "#183650"},
    {"label": "Non-recoded (IEEE 754)", "color": "#F1B75E",
     "edgecolor": "#694621", "hatch": "///"},
)


def read_modules(path):
    with path.open(newline="") as source:
        rows = {}
        for row in csv.DictReader(source):
            name = row["module"]
            if name in rows:
                raise ValueError(f"{path.name}: duplicate module {name}")
            rows[name] = row
    return rows


def plot(metric, ylabel, tick, split_resources, names, series, output):
    indices = range(len(names))
    has_split = split_resources and {"boom_core", "boom_tile"} <= set(names)
    values = [value for data in series for value in data]
    low_ceiling = (max((value for data in series for name, value in zip(names, data)
                        if name not in {"boom_core", "boom_tile"}), default=0)
                   if has_split else 0)
    low_ceiling = math.ceil(low_ceiling / tick) * tick
    if has_split:
        high_floor = math.floor(min(data[names.index(name)] for data in series
                                   for name in ("boom_core", "boom_tile")) / (5 * tick)) * (5 * tick)
        has_split = low_ceiling < high_floor
    if has_split:
        fig, (upper, lower) = plt.subplots(
            2, 1, figsize=(9.6, 4.7), sharex=True, height_ratios=(1, 1.4),
            gridspec_kw={"hspace": 0.11},
        )
        axes = [upper, lower]
        upper.set_ylim(high_floor, math.ceil(max(values) / (5 * tick)) * (5 * tick))
        upper.yaxis.set_major_locator(MultipleLocator(5 * tick))
        lower.set_ylim(0, low_ceiling)
        upper.spines["bottom"].set_visible(False)
        upper.tick_params(axis="x", bottom=False)
        for ax, y in ((upper, 0), (lower, 1)):
            ax.plot([0, 1], [y, y], transform=ax.transAxes, clip_on=False,
                    linestyle="none", marker=[(-1, -0.55), (1, 0.55)],
                    markersize=8, color="#333333", markeredgewidth=0.8)
    else:
        fig, lower = plt.subplots(figsize=(9.6, 4.55))
        axes = [lower]
        lower.set_ylim(0, math.ceil(max(values) * 1.07 / tick) * tick or tick)

    for ax in axes:
        for offset, data, style in zip((-0.20, 0.20), series, STYLES):
            ax.bar([i + offset for i in indices], data, width=0.36, linewidth=0.55, **style)
        if metric != "delay_ns":
            ax.yaxis.set_major_formatter(FuncFormatter(lambda value, _: f"{value:,.0f}"))
        ax.grid(axis="y", color="#D8DDE3", linewidth=0.55)
        ax.set_axisbelow(True)
    lower.yaxis.set_major_locator(MultipleLocator(tick))
    lower.set_xticks(list(indices), [LABELS.get(name, name) for name in names],
                     rotation=38, ha="right", rotation_mode="anchor")
    lower.set_xlim(-0.65, len(names) - 0.35)
    if metric == "dsps":
        for index, (base, ieee) in enumerate(zip(*series)):
            if base == ieee == 0:
                lower.annotate("0", (index, 0), xytext=(0, 3), textcoords="offset points",
                               ha="center", va="bottom", color="#515960", fontsize=8)

    fig.subplots_adjust(left=0.115, right=0.977, bottom=0.28, top=0.875)
    fig.text(0.026, 0.577, ylabel, rotation=90, va="center", ha="center", fontsize=10)
    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="upper center", bbox_to_anchor=(0.5, 0.984),
               ncols=2, frameon=False, handlelength=2.1, columnspacing=2.7)
    fig.savefig(output / f"{metric}.pdf")
    fig.savefig(output / f"{metric}.png", dpi=300)
    plt.close(fig)


def main():
    baseline = read_modules(HERE / "baseline_results.csv")
    ieee = read_modules(HERE / "none_recoded_results.csv")
    names = list(baseline)
    missing = [name for name in names if name not in ieee]
    if missing:
        raise ValueError(f"Missing non-recoded results for {', '.join(missing)}")

    output = HERE / "figures"
    output.mkdir(exist_ok=True)
    with plt.rc_context({
        "font.family": "serif", "font.serif": ["DejaVu Serif"],
        "font.size": 9, "axes.spines.top": False, "axes.spines.right": False,
        "axes.linewidth": 0.8, "axes.edgecolor": "#333333",
        "xtick.major.size": 3, "ytick.major.size": 3,
        "hatch.linewidth": 0.45, "pdf.fonttype": 42,
    }):
        for metric, ylabel, tick, split_resources in METRICS:
            series = [[float(rows[name][metric]) for name in names] for rows in (baseline, ieee)]
            plot(metric, ylabel, tick, split_resources, names, series, output)


if __name__ == "__main__":
    main()
