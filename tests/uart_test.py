"""Drive actual serial bits through the complete wrapper and embedded RAM."""

import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from sw.compiler import transform
from sw.uart import Link


def run(exe):
    m = json.loads(Path("examples/mlp.json").read_text())
    samples = json.loads(Path("examples/heldout.json").read_text())
    x = [transform(s["pixels"]) for s in samples[:16]]
    with subprocess.Popen([exe], stdin=subprocess.PIPE, stdout=subprocess.PIPE) as p:
        link = Link(p.stdout, p.stdin)
        try:
            assert link.request("I") == 0x58340102
            for op, idx, payload, code in [
                ("W", 2048, 1, 128),
                ("R", 65535, 0, 128),
                ("S", 6, 0, 128),
                ("Z", 1, 0, 128),
                ("G", 0, 256, 128),
                ("G", 0, 48, 1),
                ("G", 0, 128, 2),
            ]:
                link.request(op, idx, payload, code)
            assert link.request("W", 2047, 0x01234567) == 0x01234567
            assert link.request("R", 2047) == 0x01234567
            for n, fmt, dual, warm in [
                (3, 0, True, False),
                (1, 1, False, True),
                (16, 2, True, True),
            ]:
                stats, got = link.run(m, x[:n], fmt, dual, warm)
                r = (0 if warm else 409) + n * (16 if fmt else 8)
                c = 378 * ((n + 1) // 2 if dual else n)
                expected = dict(
                    cycles=2 * r + 13 * n + c,
                    reads=r,
                    writes=13 * n,
                    stalls=r,
                    compute=c,
                    resident=1,
                )
                assert stats == expected, (stats, expected)
                print("PASS", n, ("int8", "fp16", "bf16")[fmt], stats, flush=True)
            link.request("W", 0, 0)
            link.request("G", 0, 0, 3)
            assert link.request("S", 5) == 0
            print("PASS", exe, "serial transactions", link.packets, flush=True)
        finally:
            p.stdin.close()
            p.wait(timeout=5)
        assert p.returncode == 0


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Do not disable assertions")
    run(sys.argv[1])
