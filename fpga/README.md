# Experimental ULX3S reference build

This directory contains an **untested** FPGA configuration. The assumed board is ULX3S v2.0–v2.1 with an LFE5U-85F, CABGA381 and speed grade 6. Check the exact board, voltage, FPGA suffix, clock, schematic and USB serial connections before any use. The build does not program a device or flash. No physical board model was confirmed.

[Upstream ULX3S constraints](https://github.com/ulx3s/blink/blob/main/ulx3s_v20.lpf) informed the four signal assignments. Names are relative to the FPGA.

| Port | Package pin | Use |
|---|---|---|
| clk | G2 | 25 MHz input |
| arst_n | D6 | Active-low reset |
| rx | M1 | From host serial TX |
| tx | L4 | To host serial RX |

## Pipelined RTL

On the same ECP5-85F, speed 6, CABGA381, seed 7, router2 and 100 MHz constraint, the routed internal clock estimate reached **70.86 MHz**. The 100 MHz target failed. The design still uses the direct 25 MHz clock and has no physical board measurement.

| Routed metric | Original | Pipelined |
|---|---:|---:|
| Fmax estimate (MHz) | 32.81 | 70.86 |
| Longest synchronous path (ns) | 30.477 | 14.113 |
| Margin against 10 ns (ns) | −20.477 | −4.113 |
| TRELLIS_COMB | 10,475 | 10,636 |
| TRELLIS_FF | 3,511 | 4,214 |
| DP16KD | 6 | 6 |
| MULT18X18D | 17 | 16 |

The longest path now runs from the staging RAM output through the header validation logic to the parameter index clock enable. The report attributes 6.738 ns to logic and 7.375 ns to routing. The input converter uses three registered stages after RAM capture. Its drain overlaps bias issue. The saved benchmarks and predictions matched the new simulation byte for byte.

Run `make board` with the pinned dependencies. Inspect `build/route.json` and the final frequency in `build/route.log`. The script allows a timing failure to collect evidence and checks the 25 MHz operating requirement before packing. A successful round trip alone does not demonstrate 100 MHz timing closure.

## Archived baseline

The links below and the checked-in bitstream refer to the original RTL at commit `1d0f667`. Rebuild to obtain a bitstream for the pipelined RTL.

The build uses Pyosys with the slang frontend and synth_ecp5. nextpnr-ecp5 uses seed 7 and router2, followed by a legality check. The final report has one timing warning, zero routing errors and a **32.81 MHz** internal clock estimate. The 100 MHz timing stress constraint failed. The bitstream uses the board clock directly, with no PLL. The packing script allows a build only when the estimate reaches 25 MHz, the target device string is present and four I/O cells were mapped. Ecppack produced a 447,624-byte compressed bitstream. Unpacking and repacking gave exactly the same bytes.

The routed design used 10,475 TRELLIS_COMB, 3,511 TRELLIS_FF, six DP16KD and 17 MULT18X18D sites. The longest reported synchronous path starts in staging RAM, passes through input conversion and ends in feature storage. The critical path totals about 30.48 ns. Timing estimates are for the internal clock. Physical UART timing, power and reset behavior remain unmeasured. The standalone floating-point dot block is excluded from the bitstream.

See [route report](../results/route.json), [timing log](../results/route.log) and [packing log](../results/pack.log).

## Interface

The UART uses 8N1 and 217 clocks per bit at 25 MHz, approximately 115,200 baud. Apply a reset after configuring. Send one eight-byte packet without gaps, then wait for all six response bytes. The receiver abandons incomplete commands after 16 bit periods without another valid byte. There is no packet CRC. The host driver checks the device ID, write echoes, RAM readback and result values.

Request layout is 0xA5, ASCII opcode, unsigned 16-bit index and unsigned 32-bit payload. The reply is 0x5A, status and unsigned 32-bit value. Multibyte fields are little-endian. Status 0 means success, 0x80 means bad opcode, index or payload and 1–5 are accelerator faults.

| Opcode | Action |
|---|---|
| I | Read the X4 signature 0x58340102 |
| R | Read one 32-bit SRAM word at index 0 through 2047 |
| W | Write one 32-bit word and return the payload |
| G | Run a job at base 0. Return its internal cycle count after completion |
| S | Read cycles, reads, writes, stalls, compute or resident with indices 0 through 5 |

For G, bits 3…0 encode count minus 1, bits 5…4 encode format, bit 6 enables the second core and bit 7 reuses the current model. Upper bits must be zero. A write to staging RAM does not invalidate hardware model RAM. Reload when parameters change. The host driver checks this within a single connection. An 8 KiB staging buffer holds 1 to 16 examples, with 4 KiB reserved for the model.

If a qualified operator has already configured and reset a matching board, use Python with pyserial and the correct port. This command writes the test model and inputs into volatile staging RAM and reads results. Replace COM4 with the actual serial port.

```sh
python -m pip install pyserial
python demo.py --port COM4 --count 3
```

A physical serial link can dominate latency. The full validation run uses 22,722 stop-and-wait exchanges in each mode. At 14 bytes per exchange and 10 serial bits per byte, the wire time alone would be about 27.6 seconds per mode at 115,200 baud. The controller cycles exclude this time. Faster transport and a less verbose inference protocol are needed for an end-to-end speedup.
