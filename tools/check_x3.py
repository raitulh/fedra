"""Read a local X3 archive as data. Never extract files or execute code from it."""

import argparse
import csv
import io
import json
from pathlib import Path
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]


def check(archive):
    with ZipFile(archive) as z:

        def read(suffix):
            matches = [
                i
                for i in z.infolist()
                if ("/" + i.filename.replace(chr(92), "/")).endswith("/" + suffix)
            ]
            if len(matches) != 1 or matches[0].file_size > 8 * 1024 * 1024:
                raise ValueError(f"Need one small {suffix} in X3")
            return z.read(matches[0]).decode("utf-8-sig")

        model = json.loads(read("example/mlp.json"))
        samples = json.loads(read("example/heldout.json"))
        rows = list(csv.DictReader(io.StringIO(read("results/mlp8.csv"))))
    local_model = json.loads((ROOT / "examples/mlp.json").read_text())
    diff = [
        k for k in ("w1", "w2", "b1", "b2", "shift") if model.get(k) != local_model[k]
    ]
    if diff:
        raise ValueError(f"Model fields differ {diff}")
    local_samples = json.loads((ROOT / "examples/heldout.json").read_text())

    def by_id(items):
        mapped = {int(s["index"]): s for s in items}
        if len(mapped) != 360 or len(items) != 360:
            raise ValueError("Expected 360 distinct samples")
        return mapped

    other = by_id(samples)
    for s in local_samples:
        if any(other[s["index"]][k] != s[k] for k in ("label", "pixels")):
            raise ValueError(f"Different example {s['index']}")
    old = by_id(rows)
    with (ROOT / "results/predictions.csv").open(newline="") as f:
        current = by_id(list(csv.DictReader(f)))
    for i, row in current.items():
        for field in row:
            if int(row[field]) != int(old[i][field]):
                raise ValueError(f"Trace difference at sample {i} in {field}")
    print(
        "PASS X3 model, digit set and 360 rows of hidden values, scores and predictions"
    )
    print("This checks numeric equivalence only. No timing comparison was made.")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("archive", type=Path)
    check(cli.parse_args().archive)
