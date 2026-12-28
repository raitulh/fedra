from pathlib import Path

from pyosys import libyosys as yosys

design = yosys.Design()
files = "rtl/x4_dot.sv"
for step in [
    f"read_slang --top x4_dot {files}",
    "synth_ecp5 -top x4_dot -json build/dot.json",
    "check -assert",
    "tee -o build/dot_cells.txt stat",
]:
    yosys.run_pass(step, design)
