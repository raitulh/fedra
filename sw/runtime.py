"""Run the compiled X4 RTL with single-completion memory handshakes."""

import subprocess
import tempfile
from pathlib import Path

from .compiler import decode, image, reference, unpack_result

ROOT = Path(__file__).resolve().parent.parent


def execute(raw, n, fmt=0, dual=True, warm=0, seed=0, fail=0, base=0, sim=None):
    exe = Path(sim or ROOT / "build/soc/Vraitul_x4").resolve()
    with tempfile.TemporaryDirectory() as work:
        src = Path(work) / "in.bin"
        dst = Path(work) / "out.bin"
        src.write_bytes(raw)
        params = [n, fmt, int(dual), int(warm), seed, fail, base]
        proc = subprocess.run(
            [str(exe), str(src), str(dst)] + list(map(str, params)),
            check=False,
            capture_output=True,
            text=True,
            timeout=120,
        )
        if proc.returncode:
            raise RuntimeError(proc.stderr + proc.stdout)
        keys = ["fault", "cycles", "reads", "writes", "stalls", "compute", "resident"]
        runs = [
            dict(zip(keys, map(int, line.split()), strict=True))
            for line in proc.stdout.splitlines()
            if line
        ]
        return runs[-1], dst.read_bytes()


def verify(
    m, features, fmt=0, dual=True, warm=False, seed=0, base=0, sim=None, raw=None
):
    n = len(features)
    if raw is None:
        raw = image(m, features, fmt)
    rec, out = execute(raw, n, fmt, dual, warm, seed, base=base, sim=sim)
    h = len(m["b1"])
    c = len(m["b2"])
    per_pair = h // 8 * 72 + ((c + 7) // 8) * (8 + h) + c
    groups = (n + 1) // 2 if dual else n
    if (
        rec["fault"]
        or rec["reads"] != n * (16 if fmt else 8) + (0 if warm else 409)
        or rec["writes"] != 13 * n
        or rec["compute"] != per_pair * groups
    ):
        raise ValueError((rec, h, c, n, per_pair, groups))
    skip = 409 * 8 if warm else 0
    limit = 4096 + 128 * n
    if out[skip:limit] != raw[skip:limit]:
        raise RuntimeError("Input memory changed")
    answers = []
    for i in range(n):
        x = decode(raw[4096 + i * 128 : 4096 + (i + 1) * 128], fmt)
        got = unpack_result(out, n, i, h, c)
        expected = reference(m, x)
        if got != expected:
            raise ValueError((i, got, expected))
        answers.append(got)
    return rec, answers
