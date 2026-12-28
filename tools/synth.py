from pathlib import Path

from pyosys import libyosys as yosys

design = yosys.Design()
files = " ".join(Path("rtl/files.f").read_text().split())
for step in [
    f"read_slang --top raitul_x4 {files}",
    "synth_ecp5 -top raitul_x4 -json build/x4.json",
    "check -assert",
    "tee -o build/cells.txt stat",
]:
    yosys.run_pass(step, design)
