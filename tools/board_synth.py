from pathlib import Path

from pyosys import libyosys as yosys

design = yosys.Design()
files = " ".join(Path("rtl/files.f").read_text().split())
files += " rtl/rst_sync.sv rtl/x4_uart.sv"
for step in [
    f"read_slang --top x4_uart {files}",
    "synth_ecp5 -top x4_uart -json build/board.json",
    "check -assert",
    "tee -o build/board_cells.txt stat",
]:
    yosys.run_pass(step, design)
