#!/usr/bin/env python3
"""Generate a readable overview from the complete Vivado CSV."""

import csv
from pathlib import Path

HERE = Path(__file__).resolve().parent
METRICS = ["luts", "registers", "bram_tiles", "dsps", "delay_ns", "slack_ns"]


def table(rows):
    lines = [
        "| 模块 | LUT | 寄存器 | BRAM Tile | DSP | 关键路径 (ns) | Setup 裕量 (ns) |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for row in rows:
        values = [row[field] for field in METRICS]
        values[-2:] = [f"{float(value):.3f}" for value in values[-2:]]
        lines.append("| " + " | ".join([f"`{row['module']}`", *values]) + " |")
    return "\n".join(lines)


def main():
    with (HERE / "results.csv").open() as source:
        rows = list(csv.DictReader(source))
    settings = sorted({(row["part"], float(row["period_ns"]), row["vivado_version"])
                       for row in rows})
    configurations = "、".join(f"{part} / {period:g} ns / Vivado {version}"
                             for part, period, version in settings)
    lines = [
        "# Vivado 独立综合结果",
        "",
        f"共 {len(rows)} 个独立综合实例。综合设置为 {configurations}。",
        "关键路径延迟取综合后的 DATAPATH_DELAY。完整数据及路径端点见 [results.csv](results.csv)。",
        "",
    ]
    violations = [row for row in rows if float(row["slack_ns"]) < 0]
    if violations:
        lines.extend(("## Setup 裕量为负的独立实例", "", table(violations), ""))
    for group in ("BOOM", "Rocket Chip", "HardFloat IEEE", "HardFloat RecFN", "HardFloat raw"):
        selected = [row for row in rows if row["group"] == group]
        if selected:
            lines.extend((f"## {group}", "", table(selected), ""))
    (HERE / "summary.md").write_text("\n".join(lines))


if __name__ == "__main__":
    main()
