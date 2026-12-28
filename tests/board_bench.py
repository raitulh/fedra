"""Replay all held-out images through the UART pins and actual staging RAM."""

import csv
import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from sw.compiler import transform
from sw.uart import Link


def run(executable):
    samples = json.loads(Path("examples/heldout.json").read_text())
    model = json.loads(Path("examples/mlp.json").read_text())
    if len(samples) != 360:
        raise ValueError("Expected 360 test digits")
    logs = []
    for dual in (False, True):
        ok = 0
        cycles = 0
        total = 0
        with subprocess.Popen(
            [executable], stdin=subprocess.PIPE, stdout=subprocess.PIPE
        ) as p:
            link = Link(p.stdout, p.stdin)
            try:
                for pos in range(0, len(samples), 16):
                    subset = samples[pos : pos + 16]
                    n = len(subset)
                    x = [transform(s["pixels"]) for s in subset]
                    start_packets = link.packets
                    stats, pred = link.run(model, x, 0, dual, pos > 0)
                    packets = link.packets - start_packets
                    matched = sum(
                        o[2] == s["label"] for o, s in zip(pred, subset, strict=True)
                    )
                    r = 8 * n + (0 if pos else 409)
                    compute = 378 * ((n + 1) // 2 if dual else n)
                    if (
                        stats["cycles"] != compute + 2 * r + 13 * n
                        or stats["stalls"] != r
                    ):
                        raise ValueError(stats)
                    logs.append(
                        {
                            "cores": 1 + int(dual),
                            "start_index": pos,
                            "images": n,
                            "correct": matched,
                            "packets": packets,
                            **stats,
                        }
                    )
                    ok += matched
                    cycles += stats["cycles"]
                    total += n
                if ok != 353 or total != 360:
                    raise ValueError("Digit score changed")
                print(
                    "PASS",
                    int(dual) + 1,
                    "core mode,",
                    ok,
                    "of",
                    total,
                    "correct,",
                    cycles,
                    "job cycles,",
                    link.packets,
                    "serial transactions",
                    flush=True,
                )
            finally:
                p.stdin.close()
                p.wait(timeout=10)
            if p.returncode:
                raise ValueError("UART process failed")
    with open("build/board_bench.csv", "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(logs[0]))
        writer.writeheader()
        writer.writerows(logs)


if __name__ == "__main__":
    run(sys.argv[1])
