import json
import math
import os
import subprocess
from pathlib import Path

r = json.loads(Path("build/route.json").read_text())
clocks = list(r["fmax"].values())
if (
    len(clocks) != 1
    or not math.isfinite(clocks[0]["achieved"])
    or clocks[0]["achieved"] < 25
):
    raise SystemExit("25 MHz nominal clock margin unavailable")
print("Internal clock timing", clocks)
if (
    r["utilization"]["TRELLIS_IO"]["used"] != 4
    or "LFE5U-85F" not in Path("build/ulx3s.config").read_text()
):
    raise SystemExit("Unexpected port count or device")
pack = os.environ.get("ECPPACK", "yowasp-ecppack")
unpack = os.environ.get("ECPUNPACK", "yowasp-ecpunpack")
out = Path("build/X4-ULX3S-85F-v20.bit")
subprocess.run([pack, "build/ulx3s.config", str(out), "--compress"], check=True)
subprocess.run([unpack, str(out), "build/decoded.config"], check=True)
subprocess.run(
    [pack, "build/decoded.config", "build/repacked.bit", "--compress"], check=True
)
if out.read_bytes() != Path("build/repacked.bit").read_bytes():
    raise SystemExit("Bitstream round trip mismatch")
print("PASS offline byte-for-byte bitstream round trip", out.stat().st_size)
