"""Build the offline trace viewer. The HTML template requires no network assets."""

import csv
import json
from pathlib import Path

root = Path(__file__).resolve().parents[1]


def read_rows(stem):
    with (root / "results" / (stem + ".csv")).open(newline="") as f:
        return list(csv.DictReader(f))


samples = json.loads((root / "examples/heldout.json").read_text())
model = json.loads((root / "examples/mlp.json").read_text())
traces = []
for s, row in zip(samples, read_rows("predictions"), strict=True):
    if s["index"] != int(row["index"]):
        raise ValueError("Unexpected sample order")
    traces.append(
        [
            s["index"],
            s["pixels"],
            s["label"],
            int(row["prediction"]),
            [int(row[f"logit{i}"]) for i in range(10)],
            [int(row[f"hidden{i}"]) for i in range(32)],
        ]
    )
bench = []
for row in read_rows("bench"):
    mode = (
        1
        if row["cache"] == "warm"
        else 2
        if row["seed"] != "0"
        else {"int8": 0, "fp16": 3, "bf16": 4}[row["format"]]
    )
    bench.append(
        [
            int(row["images"]),
            mode,
            int(row["cores"]),
            int(row["cycles"]),
            int(row["compute"]),
            int(row["stalls"]),
        ]
    )
template = (root / "tools/lab.template.html").read_text(encoding="utf-8")
data = json.dumps([bench, traces, model], separators=(",", ":")).replace("<", r"\u003c")
(root / "Raitul-X4-Lab.html").write_text(
    template.replace("__RESULTS__", data), encoding="utf-8"
)
