"""Compile an X4 buffer. Optionally run it on Verilator or an already configured board."""

import argparse
import json
from pathlib import Path

from sw.compiler import FORMATS, decode, image, reference, transform
from sw.runtime import ROOT, verify


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument(
        "--model",
        type=Path,
        default=ROOT / "examples/mlp.json",
        help="X4 quantized dense network JSON",
    )
    cli.add_argument(
        "--features",
        type=Path,
        help="JSON array of 64-value rows in integer feature units",
    )
    cli.add_argument(
        "--count",
        type=int,
        help="number of rows from the start, default all or 3 on UART",
    )
    cli.add_argument("--format", choices=FORMATS, default=FORMATS[0])
    cli.add_argument(
        "--export", type=Path, help="destination for the packed binary RAM image"
    )
    group = cli.add_mutually_exclusive_group()
    group.add_argument(
        "--sim", action="store_true", help="run a compiled RTL simulation"
    )
    group.add_argument("--port", help="UART port of configured X4 FPGA, e.g. COM4")
    cli.add_argument("--single", action="store_true", help="disable the second core")
    cli.add_argument(
        "--warm",
        action="store_true",
        help="prime the cache first and report only the second job",
    )
    cli.add_argument(
        "--wait-seed", type=int, default=0, help="simulate memory delays with this seed"
    )
    args = cli.parse_args()
    if not (args.sim or args.port) and (args.warm or args.single):
        cli.error("Use --single and --warm with --sim or --port")
    if not 0 <= args.wait_seed < 2**32 or (args.wait_seed and not args.sim):
        cli.error("Choose a 32-bit unsigned wait seed for --sim")
    m = json.loads(args.model.read_text())
    fmt = FORMATS.index(args.format)
    if args.features:
        x = json.loads(args.features.read_text())
    else:
        data = json.loads((ROOT / "examples/heldout.json").read_text())
        x = [transform(d["pixels"]) for d in data]
    limit = min(len(x), 16 if args.port else 65535)
    n = (
        args.count
        if args.count is not None
        else (min(3, limit) if args.port else limit)
    )
    if not 1 <= n <= limit:
        cli.error(f"Select 1 to {limit} examples")
    x = x[:n]
    raw = image(m, x, fmt)
    if args.export:
        args.export.write_bytes(raw)
        print("RAM image", args.export, len(raw), "bytes")
    if args.sim:
        if not (ROOT / "build/soc/Vraitul_x4").exists():
            cli.error("Run make sim first")
        rec, answers = verify(
            m, x, fmt, not args.single, args.warm, args.wait_seed, raw=raw
        )
        print("Verilator RTL counters", rec)
    elif args.port:
        import serial

        from sw.uart import Link

        with serial.Serial(args.port, 115200, timeout=2, write_timeout=2) as port:
            link = Link(port)
            if args.warm:
                link.run(m, x[:1], fmt, not args.single)
            rec, answers = link.run(m, x, fmt, not args.single, args.warm)
            print("Board counters excluding serial I/O", rec)
    else:
        answers = [
            reference(m, decode(raw[4096 + i * 128 : 4224 + i * 128], fmt))
            for i in range(n)
        ]
        print("Python integer reference")
    print(
        "Input",
        args.format,
        "Count",
        n,
        "First prediction",
        answers[0][2],
        "First logits",
        answers[0][1],
    )
    if (
        not args.features
        and args.model.resolve() == (ROOT / "examples/mlp.json").resolve()
    ):
        ok = sum(a[2] == s["label"] for a, s in zip(answers, data))
        print(f"Correct digits {ok}/{n} ({ok / n:.2%})")


if __name__ == "__main__":
    main()
