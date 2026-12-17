"""Reproducible software-only CAD-to-ROS-CSV fixture benchmark.

Run from the repository root with::

    python benchmarks/benchmark_fixture.py --runs 30

This measures STL load/edge extraction and ROS CSV export separately on the
bundled two-plate fixture. It does not measure robot motion or welding.
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import platform
import statistics
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "data" / "two_plates.stl"
sys.path.insert(0, str(ROOT))

from cad.loader import load_cad
from core.exporter import export_ros_csv


def cpu_name() -> str:
    try:
        for line in Path("/proc/cpuinfo").read_text().splitlines():
            if line.lower().startswith("model name"):
                return line.split(":", 1)[1].strip()
    except OSError:
        pass
    return platform.processor() or "unknown"


def one_run(output: Path) -> dict:
    start = time.perf_counter_ns()
    model = load_cad(FIXTURE)
    loaded_ns = time.perf_counter_ns() - start
    if model["kind"] != "stl":
        raise AssertionError(f"expected STL loader, got {model['kind']}")

    export_start = time.perf_counter_ns()
    exported = export_ros_csv(model["edges"], output, step_mm=2.0)
    export_ns = time.perf_counter_ns() - export_start

    with Path(exported["csv"]).open(newline="", encoding="utf-8") as stream:
        reader = csv.DictReader(stream)
        expected_header = ["X_mm", "Y_mm", "Z_mm", "Tx", "Ty", "Tz", "Edge_ID"]
        if reader.fieldnames != expected_header:
            raise AssertionError(f"unexpected ROS CSV header: {reader.fieldnames}")
        rows = list(reader)

    if len(model["edges"]) != exported["edges"]:
        raise AssertionError("edge count changed during export")
    if len(rows) != exported["points"]:
        raise AssertionError("CSV row count does not match export metadata")
    if any(not all(row[key].strip() for key in expected_header) for row in rows):
        raise AssertionError("CSV contains an empty value")
    for row in rows:
        tangent_length = math.sqrt(sum(float(row[key]) ** 2
                                       for key in ("Tx", "Ty", "Tz")))
        if not math.isclose(tangent_length, 1.0, rel_tol=1e-5):
            raise AssertionError(f"non-normalized tangent: {tangent_length}")

    return {
        "edges": len(model["edges"]),
        "points": len(rows),
        "load_extract_ms": loaded_ns / 1_000_000,
        "ros_csv_export_ms": export_ns / 1_000_000,
        "total_ms": (loaded_ns + export_ns) / 1_000_000,
        "csv_bytes": Path(exported["csv"]).stat().st_size,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runs", type=int, default=30)
    args = parser.parse_args()
    if args.runs < 1:
        parser.error("--runs must be at least 1")

    with tempfile.TemporaryDirectory(prefix="weldos-benchmark-") as temp_dir:
        output = Path(temp_dir) / "fixture_ros.csv"
        for _ in range(5):
            one_run(output)
        samples = [one_run(output) for _ in range(args.runs)]

    summary = {
        "scope": "software fixture benchmark only; no robot or welder",
        "fixture": str(FIXTURE.relative_to(ROOT)),
        "runs": args.runs,
        "warmup_runs": 5,
        "python": platform.python_version(),
        "platform": platform.platform(),
        "cpu": cpu_name(),
        "edges": samples[-1]["edges"],
        "exported_waypoints": samples[-1]["points"],
        "csv_bytes": samples[-1]["csv_bytes"],
        "median_ms": {
            key: round(statistics.median(sample[key] for sample in samples), 3)
            for key in ("load_extract_ms", "ros_csv_export_ms", "total_ms")
        },
        "min_ms": {
            key: round(min(sample[key] for sample in samples), 3)
            for key in ("load_extract_ms", "ros_csv_export_ms", "total_ms")
        },
    }
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
