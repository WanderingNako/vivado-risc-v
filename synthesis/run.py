#!/usr/bin/env python3
"""Synthesize BOOM and Rocket Chip RTL tops out of context."""

import argparse
import csv
import os
import re
import subprocess
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "synthesis"
BOARD_RTL = ROOT / "workspace/Rocket64x1/system-genesys2/RocketSystem.v"
BOARD_JOBS = (
    ("BOOM", "boom_core", "BoomCore"),
    ("BOOM", "boom_tile", "BoomTile"),
    ("BOOM", "boom_ifpu", "IntToFPUnit"),
    ("BOOM", "boom_fpu", "FPU"),
    ("BOOM", "boom_fpu_exe", "FPUExeUnit"),
    ("BOOM", "boom_divsqrt", "FDivSqrtUnit"),
    ("Rocket Chip", "rocket_int_to_fp", "IntToFP"),
    ("Rocket Chip", "rocket_fma_f32", "FPUFMAPipe_l4_f32"),
    ("Rocket Chip", "rocket_fma_f64", "FPUFMAPipe_l4_f64"),
    ("Rocket Chip", "rocket_muladd_pipe_f32", "MulAddFNPipe_l2_e8_s24"),
    ("Rocket Chip", "rocket_muladd_pipe_f64", "MulAddFNPipe_l2_e11_s53"),
    ("Rocket Chip", "rocket_fp_to_fp", "FPToFP"),
    ("Rocket Chip", "rocket_fp_to_int", "FPToInt"),
)
TOP_ALIASES = {
    "MulAddFNPipe_l2_e8_s24": "MulAddRecFNPipe_l2_e8_s24",
    "MulAddFNPipe_l2_e11_s53": "MulAddRecFNPipe_l2_e11_s53",
}
TOPS_FROM_FULL_RTL = {"boom_core", "boom_tile"}
MEASUREMENTS = {
    "luts": ("Slice LUTs*", "Slice LUTs"),
    "logic_luts": ("LUT as Logic",),
    "memory_luts": ("LUT as Memory",),
    "registers": ("Slice Registers",),
    "bram_tiles": ("Block RAM Tile",),
    "dsps": ("DSPs",),
}
MODULE = re.compile(r"^module\s+(\w+)\b.*?^endmodule[^\n]*\n?", re.M | re.S)
INSTANCE = re.compile(r"^\s*(\w+)\s+(?:#\s*\([^;]*?\)\s*)?(\w+)\s*\(", re.M)
PATH_COLUMNS = ["delay_ns", "slack_ns", "startpoint", "endpoint"]


def run(command, **kwargs):
    return subprocess.run([str(arg) for arg in command], check=True, **kwargs)


def modules(rtl):
    matches = list(MODULE.finditer(rtl))
    if not matches:
        raise ValueError("No Verilog module declarations found")
    return rtl[:matches[0].start()], {m[1]: m[0] for m in matches}


def subset(top, preamble, definitions):
    chosen = set()

    def visit(name):
        if name in chosen:
            return
        chosen.add(name)
        for child, _ in INSTANCE.findall(definitions[name]):
            if child in definitions:
                visit(child)

    visit(top)
    return preamble + "\n".join(body for name, body in definitions.items() if name in chosen)


def has_clock(body):
    ports = re.sub(r"//[^\n]*", "", body.split(");", 1)[0])
    return bool(re.search(r"\binput\b[^;]*?\bclock\b", ports))


def collect(args, job):
    group, name, top = job
    out = args.work / name
    report = (out / "utilization.rpt").read_text()
    constraints = (out / "constraints.xdc").read_text()
    log = (out / "vivado.log").read_text()
    command = re.search(r"^Command: synth_design -top (\S+) -part (\S+)", log, re.M)
    period = re.search(r"^create_clock .* -period (\S+)", constraints, re.M)
    version = re.search(r"^\| Tool Version\s*: Vivado v\.?(\S+)", report, re.M)
    if not all((command, period, version)):
        raise ValueError(f"Missing synthesis settings in {out}")
    if command[1] != top:
        raise ValueError(f"Report top {command[1]} does not match {top} in {out}")
    area = {}
    for line in report.splitlines():
        columns = [column.strip() for column in line.split("|")]
        if len(columns) > 3:
            area[columns[1]] = columns[2].replace(",", "")
    numbers = {field: next((area[label] for label in labels if label in area), "")
               for field, labels in MEASUREMENTS.items()}
    for required in ("luts", "registers", "bram_tiles", "dsps"):
        if not numbers[required]:
            raise ValueError(f"Missing {required} in {out / 'utilization.rpt'}")
    with (out / "path.tsv").open() as file:
        path = next(csv.DictReader(file, delimiter="\t"))
    if not all(path.get(field) for field in PATH_COLUMNS):
        raise ValueError(f"Incomplete timing path in {out / 'path.tsv'}")
    return {
        "group": group, "module": name, "rtl_top": top, **numbers, **path,
        "part": command[2], "period_ns": period[1], "vivado_version": version[1],
    }


def synthesize(args, job, board):
    _, name, top = job
    out = args.work / name
    out.mkdir(parents=True, exist_ok=True)

    rtl = args.rtl
    clock = has_clock(board[1][top])
    threads = args.core_threads
    if name not in TOPS_FROM_FULL_RTL:
        rtl = out / "design.sv"
        rtl.write_text(subset(top, *board))
        threads = args.threads

    with (out / "vivado.log").open("w") as log:
        run([args.vivado, "-mode", "batch", "-nojournal", "-nolog",
             "-source", SCRIPTS / "ooc.tcl", "-tclargs", top, args.part,
             rtl, args.period, threads, int(clock)], cwd=out,
            env={**os.environ, "XILINX_LOCAL_USER_DATA": "no"},
            stdout=log, stderr=subprocess.STDOUT)
    collect(args, job)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work", type=Path, default=ROOT / "workspace/synthesis-upper")
    parser.add_argument("--results", type=Path, default=SCRIPTS / "upper-results.csv")
    parser.add_argument("--rtl", type=Path, default=BOARD_RTL)
    parser.add_argument("--vivado", default="vivado")
    parser.add_argument("--part", default="xc7k325tffg900-2")
    parser.add_argument("--period", type=float, default=20.0)
    parser.add_argument("--jobs", type=int, default=8)
    parser.add_argument("--threads", type=int, default=2)
    parser.add_argument("--core-threads", type=int, default=4)
    parser.add_argument("--collect", action="store_true", help="Collect results without invoking Vivado.")
    parser.add_argument("--only", default=".*", help="Regex selecting job IDs.")
    args = parser.parse_args()
    args.work = args.work.resolve()
    args.rtl = args.rtl.resolve()
    args.work.mkdir(parents=True, exist_ok=True)

    selected = [job for job in BOARD_JOBS if re.search(args.only, job[1])]
    if not selected:
        parser.error("No job IDs matched --only")

    try:
        board = modules(args.rtl.read_text())
    except (OSError, ValueError) as error:
        parser.error(f"Cannot read board RTL: {error}")

    jobs = []
    for group, name, top in selected:
        candidates = (top, TOP_ALIASES[top]) if top in TOP_ALIASES else (top,)
        actual_top = next((candidate for candidate in candidates if candidate in board[1]), None)
        if actual_top is None:
            parser.error(f"{name}: expected one of {', '.join(candidates)} in {args.rtl}")
        jobs.append((group, name, actual_top))

    errors = []
    if not args.collect:
        with ThreadPoolExecutor(max_workers=args.jobs) as pool:
            futures = {pool.submit(synthesize, args, job, board): job[1] for job in jobs}
            for future in as_completed(futures):
                name = futures[future]
                try:
                    future.result()
                    print(f"OK   {name}", flush=True)
                except Exception as error:
                    errors.append(name)
                    print(f"FAIL {name}: {error}. See {args.work / name}", flush=True)

    rows = []
    for job in jobs:
        if job[1] in errors:
            continue
        try:
            rows.append(collect(args, job))
        except (OSError, ValueError, StopIteration) as error:
            errors.append(job[1])
            print(f"FAIL {job[1]}: {error}", flush=True)
    if rows:
        args.results.parent.mkdir(parents=True, exist_ok=True)
        with args.results.open("w", newline="") as output:
            writer = csv.DictWriter(output, fieldnames=list(rows[0]), lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
    if errors:
        raise SystemExit(f"{len(errors)} jobs failed or are incomplete")


if __name__ == "__main__":
    main()
