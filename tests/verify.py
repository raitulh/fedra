"""Compare both scheduling modes against a bit-exact integer reference."""

import csv
import json
import random
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from sw.compiler import FORMATS, compile_model, image, quantized, transform
from sw.runtime import execute, verify


def check_conversion():
    observed = subprocess.check_output(["build/quant/Vx4_quant"])
    assert len(observed) == 131072
    for i, q in enumerate(observed):
        ref = quantized(i & 65535, 1 + (i >> 16))
        assert q == ref & 255, (hex(i), ref, q)
    print("PASS every binary16 and bfloat16 input pattern", len(observed))


def benchmark(m, samples):
    x = [transform(row["pixels"]) for row in samples]
    bench = []
    golden = None
    for n in (1, 2, 3, 8, 15, 16, 359, 360):
        for dual in (False, True):
            for warm, seed, fmt in [
                (False, 0, 0),
                (True, 0, 0),
                (False, 729, 0),
                (False, 0, 1),
                (False, 0, 2),
            ]:
                rec, answers = verify(m, x[:n], fmt, dual, warm, seed, base=51)
                bench.append(
                    dict(
                        images=n,
                        cores=1 + dual,
                        cache="warm" if warm else "cold",
                        seed=seed,
                        format=FORMATS[fmt],
                        **rec,
                    )
                )
                if n == 360:
                    if golden is None:
                        golden = answers
                    assert answers == golden
    correct = sum(a[2] == s["label"] for a, s in zip(golden, samples))
    assert correct == 353
    with open("build/bench.csv", "w", newline="") as f:
        table = csv.DictWriter(f, fieldnames=list(bench[0]))
        table.writeheader()
        table.writerows(bench)
    with open("build/predictions.csv", "w", newline="") as f:
        t = csv.writer(f)
        t.writerow(
            ["index", "label", "prediction"]
            + [f"logit{i}" for i in range(10)]
            + [f"hidden{i}" for i in range(32)]
        )
        for s, (h, y, p) in zip(samples, golden):
            t.writerow([s["index"], s["label"], p] + y + h)
    print(
        "PASS",
        len(bench),
        "batch configurations, predictions",
        correct,
        "of",
        len(golden),
    )
    return bench


def load_faults(m, samples):
    x = [transform(s["pixels"]) for s in samples[:3]]
    for fmt in (1, 2):
        raw = image(m, x, fmt)
        for seed in (0, 729):
            # First/last word of each core, including the boundary of the pair.
            for beat in (0, 1, 14, 15, 16, 17, 30, 31):
                r, out = execute(raw, 3, fmt, dual=True, seed=seed, fail=410 + beat)
                assert r["fault"] == 4 and not r["resident"] and out == raw
                assert r["reads"] == 410 + beat and r["writes"] == r["compute"] == 0
    print("PASS 32 FP input faults, both cores, continuous and stalled reads")


def activation_boundaries():
    # Isolate the hidden scaling path. Exercise both sides of rounding and
    # saturation, including shift zero, a sign bit and the largest positive sum.
    for s in range(32):
        half = (1 << s) // 2
        values = [-(1 << 31), -1, 0, (1 << 31) - 1]
        for n in (0, 1, 126, 127):
            for delta in (-1, 0, 1):
                values.append(min((1 << 31) - 1, (n << s) + half + delta))
        m = dict(
            w1=[[0] * 16 for _ in range(64)],
            b1=values,
            w2=[[1, -1] for _ in range(16)],
            b2=[(1 << 31) - 1, -(1 << 31)],
            shift=s,
        )
        verify(m, [[0] * 64] * 3, fmt=s % 3, dual=True, seed=s)
    print("PASS all 32 shifts, rounding boundaries, saturation and signed wrap")


def score_boundaries():
    # Exercise the last comparison before SAVE, including a tie with class 0.
    for c in range(1, 17):
        for tie in (False, True):
            scores = [-(1 << 31)] * c
            scores[-1] = (1 << 31) - 1
            if tie:
                scores[0] = scores[-1]
            m = dict(
                w1=[[0] * 8 for _ in range(64)],
                b1=[0] * 8,
                w2=[[0] * c for _ in range(8)],
                b2=scores,
                shift=0,
            )
            verify(m, [[0] * 64] * 3, dual=True, seed=729 if tie else 0)
    print("PASS 32 last-class and first-index tie checks, including odd batches")


def random_models():
    rng = random.Random(421)
    for i in range(64):
        h = 8 * (i % 4 + 1)
        c = (i // 4) + 1

        def matrix(a, b):
            return [[rng.randrange(-128, 128) for _ in range(b)] for _ in range(a)]

        def biases(n):
            return [
                rng.choice([-(2**31), 2**31 - 1, rng.randrange(-10000, 10001)])
                for _ in range(n)
            ]

        m = dict(
            w1=matrix(64, h),
            w2=matrix(h, c),
            b1=biases(h),
            b2=biases(c),
            shift=[0, 1, 7, 8, 15, 21, 30, 31][i % 8],
        )
        if i in (0, 63):
            m.update(w2=[[0] * c for _ in range(h)], b2=[-2] * c)
        n = 1 + i % 7
        features = matrix(n, 64)
        mode = i % 3
        data = image(m, features, mode)
        if mode:
            raw = bytearray(data)
            raw[4096 : 4096 + n * 128] = rng.randbytes(n * 128)
            data = bytes(raw)
        for dual in (False, True):
            verify(
                m,
                features,
                mode,
                dual,
                i % 2 == 0,
                i + 1,
                base=4194304 - 512 - n * 32,
                raw=data,
            )
    print(
        "PASS 64 extra model shapes, both core modes, variable wait states, ties and signed overflow"
    )


def faults(m, samples):
    good = image(m, [transform(s["pixels"]) for s in samples[:3]])
    for code, n, mode, warm, fail, base in [
        (1, 0, 0, 0, 0, 0),
        (1, 1, 3, 0, 0, 0),
        (1, 3, 0, 0, 0, 4194304 - 607),
        (2, 3, 0, 2, 0, 0),
        (2, 3, 0, 3, 0, 0),
        (2, 3, 0, 4, 0, 0),
    ] + [(4, 3, 0, 0, x, 0) for x in [1, 2, 409, 411, 427, 454]]:
        rec, result = execute(good, n, mode, True, warm, 493, fail, base)
        assert rec["fault"] == code, (rec, code)
        if fail:
            assert rec["resident"] == 0
        if not fail:
            assert rec["writes"] == 0
    for i, value in [(7, 0), (3, 9), (0, 32), (1, 0), (1, 7), (1, 40), (2, 0), (2, 17)]:
        bad = bytearray(good)
        bad[i] = value
        r, o = execute(bad, 3, seed=37)
        assert r["fault"] == 3 and r["reads"] == 1 and o == bad
    for key, val in [
        ("w1", [[0]]),
        ("b1", [1] * 33),
        ("b2", []),
        ("shift", -1),
        ("shift", 32),
    ]:
        bad = {**m, key: val}
        try:
            compile_model(bad)
        except ValueError:
            continue
        raise AssertionError(key)
    print("PASS 20 hardware fault checks and 5 compiler rejection tests")


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Do not disable assertions")
    m = json.loads(Path("examples/mlp.json").read_text())
    samples = json.loads(Path("examples/heldout.json").read_text())
    check_conversion()
    faults(m, samples)
    load_faults(m, samples)
    activation_boundaries()
    score_boundaries()
    random_models()
    benchmark(m, samples)
