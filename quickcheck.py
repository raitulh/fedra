"""Portable consistency checks on shipped data and saved evidence without an FPGA."""

import csv
import hashlib
import json
from pathlib import Path

from sw.compiler import compile_model, image, reference, transform

root = Path(__file__).resolve().parent


def validate():
    if not __debug__:
        raise RuntimeError("Assertions must be enabled")
    manifest = root / "SHA256SUMS"
    if manifest.exists():
        lines = manifest.read_text().splitlines()
        for line in lines:
            digest, rel = line.split("  ", 1)
            path = (root / rel).resolve()
            assert (
                path.is_relative_to(root)
                and hashlib.sha256(path.read_bytes()).hexdigest() == digest
            ), rel
        print("PASS file integrity", len(lines))

    def load(name):
        return json.loads((root / f"examples/{name}.json").read_text())

    def rows(name):
        with (root / f"results/{name}.csv").open(newline="") as f:
            return list(csv.DictReader(f))

    m = load("mlp")
    samples = load("heldout")
    train = load("train_indices")
    assert len(samples) == 360 and len(train) == 1437
    assert sorted(train + [s["index"] for s in samples]) == list(range(1797))
    assert len(compile_model(m)) == 4096
    assert (
        image(m, [transform(s["pixels"]) for s in samples[:3]])
        == (root / "examples/three-int8.bin").read_bytes()
    )
    correct = 0
    for row, s in zip(rows("predictions"), samples, strict=True):
        h, l, p = reference(m, transform(s["pixels"]))
        assert (int(row["index"]), int(row["label"]), int(row["prediction"])) == (
            s["index"],
            s["label"],
            p,
        )
        assert h == [int(row[f"hidden{i}"]) for i in range(len(h))]
        assert l == [int(row[f"logit{i}"]) for i in range(len(l))]
        correct += int(p == s["label"])
    assert correct == 353
    print(
        "PASS all 360 hidden vectors, logits and predictions match the saved RTL trace"
    )
    seen = set()
    for row in rows("bench"):
        n, cores, elapsed, reads, writes, stalls, compute, seed = map(
            int,
            (
                row[k]
                for k in [
                    "images",
                    "cores",
                    "cycles",
                    "reads",
                    "writes",
                    "stalls",
                    "compute",
                    "seed",
                ]
            ),
        )
        key = (n, cores, row["format"], row["cache"], seed)
        assert key not in seen
        seen.add(key)
        assert int(row["fault"]) == 0 and int(row["resident"]) == 1
        assert elapsed == reads + writes + stalls + compute
        assert compute == 378 * ((n + cores - 1) // cores)
        assert reads == (409 if row["cache"] == "cold" else 0) + n * (
            8 if row["format"] == "int8" else 16
        )
        assert writes == 13 * n and (seed != 0 or stalls == 0)
    assert len(seen) == 80
    print("PASS accounting in 80 saved RTL benchmark rows")
    board = rows("board_bench")
    assert len(board) == 46
    for mode, elapsed in [(1, 147338), (2, 79298)]:
        jobs = [
            {k: int(v) for k, v in r.items()} for r in board if int(r["cores"]) == mode
        ]
        assert [r["start_index"] for r in jobs] == list(range(0, 360, 16))
        assert sum(r["images"] for r in jobs) == 360
        assert sum(r["cycles"] for r in jobs) == elapsed
        assert sum(r["packets"] for r in jobs) == 22722
        assert sum(r["correct"] for r in jobs) == 353
        for r in jobs:
            n = r["images"]
            assert r["compute"] == 378 * ((n + mode - 1) // mode)
            assert (
                r["reads"]
                == r["stalls"]
                == n * 8 + (409 if r["start_index"] == 0 else 0)
            )
            assert r["cycles"] == r["compute"] + 2 * r["reads"] + 13 * n
    print("PASS 46 serial-wrapper jobs in two scheduling modes")
    route = json.loads((root / "results/route.json").read_text())
    (clock,) = route["fmax"].values()
    assert 25 <= clock["achieved"] < clock["constraint"] == 100
    assert route["utilization"]["TRELLIS_IO"]["used"] == 4
    assert (root / "fpga/X4-ULX3S-85F-v20.bit").stat().st_size == 447624
    print("PASS saved route and bitstream size, physical hardware untested")


if __name__ == "__main__":
    validate()
