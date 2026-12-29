# Reproducible experiments

## Software and RTL

Python 3.10+ is sufficient to check the shipped files, compile an image or run the included integer model. Use Linux or WSL for fresh RTL simulation. The release was tested using x86-64 Linux, Python 3.12, GNU Make, g++ and the versions in the EDA requirements. Run commands in the project root.

```sh
python3 quickcheck.py
python3 demo.py --format bf16 --count 3 --export demo.bin
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements-eda.txt
make V=verilator-cli check
make V=verilator-cli uart-test UART_TICKS=217
make V=verilator-cli board-bench
python demo.py --sim --single
python demo.py --sim
python demo.py --sim --count 15 --format fp16 --warm --wait-seed 729
make synth dot-synth
make board
```

A system Verilator 5 installation can use the default `make check`. The pip distribution uses `verilator-cli`. The simulator bridge assumes a little-endian host. C++ simulators and large intermediate files are created in `build/`. The packaged `results/` directory remains unchanged. To reproduce the published tables, compare the fresh CSVs with their namesakes in `results/`. The archived route and bitstream describe the original build. For the current RTL, use `build/route.json` after `make board`. Check the achieved clock against the 100 MHz constraint even if packing succeeds. The packing threshold is 25 MHz. The stress frequency, seed and routing flags are in `tools/board.sh`.

- `make check` runs Verilator lint, UART checks with 8 clocks per serial bit, an input pipeline scoreboard, the standalone dot test and core regressions. Assertion failures must be enabled. The testbench includes injected starts while busy, input stability under stalls, a mid-load reset, a cache reload at the wrong base, injected memory faults, ties, signed wrap, invalid headers and boundary addresses.
- `make uart-test UART_TICKS=217` repeats the pin-level serial test at the board divisor. It exercises input framing recovery, invalid commands, the 8 KiB SRAM boundary and all three formats in 3,379 packets. The simulator samples digital logic. It cannot reproduce cable noise or metastability.
- `make board-bench` replays all 360 samples in both modes through the UART RTL with 8 clocks per bit to reduce simulation time. The host reads back every uploaded word and the complete active result. Its first job loads the model. The rest reuse it. Each mode issues 22,722 packets. See [board logs](../results/board_bench.log) and [all 46 jobs](../results/board_bench.csv).
- `make V=verilator-cli input-test` checks the cycle, write mask, word index and data on both feature RAM ports. It exercises consecutive beats, gaps, resets and aborted transfers with writes pending. The system suite reconstructs each request address independently and injects 32 FP load faults, checks all 32 activation shifts and tests last-class wins and ties at all 16 class counts.
- The main sweeps check all 65,536 binary16 and 65,536 bfloat16 conversions. The model suite covers every combination of 4 hidden sizes and 16 output widths, both scheduling modes and a random wait sequence. The 20 fault cases and 5 compiler rejections are separate from these shape tests.
- The isolated FP dot suite covers 5,484 transactions. Its oracle decodes the operands using Python binary formats, forms products that fit exactly in binary64, sums their exact integer ratios, then rounds once to FP32. Cases include BF16 subnormal ties, cancellation after very large finite products, both infinity signs, NaNs, a full length vector, excessive length, recovery and output backpressure. The dot block has independent synthesis statistics and no routed clock claim.
- `python tests/archive_test.py` tests the X3 comparator on synthetic agreeing and disagreeing input archives. This test cannot establish historical X3 compatibility. To check a real archive use `python tools/check_x3.py PATH_TO_X3.zip`. Expected suffixes are `example/mlp.json`, `example/heldout.json` and `results/mlp8.csv`. Any missing or mismatched field requires review.

## Model and compiler

The compiler in `sw/compiler.py` takes a two-layer quantized network in JSON. Use integer arrays w1[64][H], b1[H], w2[H][C], b2[C] and integer shift. Weights and biases must fit signed 8 and 32 bits respectively. Additional training metadata is optional. Input JSON is an array of rows, each containing 64 values in the desired feature units. INT8 rows require integers. The driver can export a packed memory image, simulate the RTL, or use a configured UART device.

```sh
python demo.py --model examples/mlp.json --features my_rows.json --format int8 --export my_buffer.bin
```

The training recipe uses scikit-learn digits, a stratified random split with seed 42 and 1,437 training and 360 held-out images. Training uses a 32-unit ReLU layer, Adam with a batch size of 64 and an initial learning rate of 0.003. Both weight matrices use their own symmetric scale. The 99.9th percentile of nonnegative training activations selects the shift, which is 8 for this artifact. The held-out examples appear in their original split order. The archived train and test indices are disjoint.

For optional retraining, use a copy of the project. Training writes new JSON files under `examples/` and the release checksums refer to the supplied model. Results can differ by library version, threading and math implementation.

```sh
python -m pip install -r requirements-train.txt
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 python tools/train.py
```

## Cycle accounting

For H hidden units and C classes, one scheduling group costs (H / 8) × 72 + ceil(C / 8) × (8 + H) + C compute cycles. The digit model costs 378. The number of groups is N in one-core mode and ceil(N / 2) in two-core mode.

A cold load costs 409 successful reads. One INT8 input needs eight reads and a floating input needs sixteen. Every result takes thirteen writes. Add the wait cycles observed at the memory port. At N = 360 with the cold INT8 model the two-core run takes 68,040 compute + 3,289 read + 4,680 write cycles = 76,009. The wrapper adds one wait cycle to each read, so the same workload across 23 jobs totals 79,298 core cycles with model reuse. This count excludes command parsing and serial transmission.

The offline lab can be rebuilt with `python tools/lab.py` from the saved CSVs and example JSON. For all 360 examples, its JavaScript arithmetic was checked against RTL hidden activations, scores and predictions. Screen checks used 1,250 and 390 pixel widths. The visualizer presents the core sweep, independent of the wrapper runs.

## Scope

The hand-written digit workload measures a small dense classifier. The runs do not measure end-to-end latency, energy, thermal behavior, large-model throughput, actual silicon frequency or performance relative to any commercial GPU. The accelerator uses a narrow command interface and a fixed two-layer schedule. The v5 processing element is retained only as a reference. The X4 MAC is pipelined and uses a different dataflow.
