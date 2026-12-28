"""Exercise the archive comparator with synthetic good and corrupted fixtures."""

import sys
import tempfile
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from contextlib import redirect_stdout
from io import StringIO

from tools.check_x3 import check


def test_archive():
    with tempfile.TemporaryDirectory() as d:
        archive = Path(d) / "fixture.zip"
        for corrupt in [False, True]:
            with zipfile.ZipFile(archive, "w") as z:
                for f in ["mlp.json", "heldout.json"]:
                    z.write("examples/" + f, "Fixture/example/" + f)
                data = Path("results/predictions.csv").read_bytes()
                if corrupt:
                    data = data.replace(b"-719,", b"-718,", 1)
                z.writestr("Fixture/results/mlp8.csv", data)
            try:
                with redirect_stdout(StringIO()):
                    check(archive)
            except ValueError as ex:
                if not corrupt or "Trace difference" not in str(ex):
                    raise
            else:
                if corrupt:
                    raise AssertionError("missed a mismatched score")
    print("PASS comparator synthetic fixtures. Historical X3 files were not used.")


if __name__ == "__main__":
    test_archive()
