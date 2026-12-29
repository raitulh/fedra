V ?= verilator
PY ?= python3
JOBS ?= 3
RTL = $(shell cat rtl/files.f)
SIM = build/soc/Vraitul_x4
QUANT = build/quant/Vx4_quant
.PHONY: all check lint sim quant synth quick clean
all: check
lint:
	$(V) -Wall --lint-only --top raitul_x4 -f rtl/files.f
$(SIM): $(RTL) tests/system.cpp rtl/files.f
	mkdir -p build/soc
	$(V) -Wall --cc --exe --build -j $(JOBS) --Mdir build/soc --top-module raitul_x4 -f rtl/files.f $(abspath tests/system.cpp)
$(QUANT): rtl/x4_quant.sv tests/quant.cpp
	mkdir -p build/quant
	$(V) -Wall --cc --exe --build -j $(JOBS) --Mdir build/quant --top-module x4_quant rtl/x4_quant.sv $(abspath tests/quant.cpp)
sim: $(SIM)
quant: $(QUANT)
INPUT = build/input/Vx4_input
.PHONY: input-test
$(INPUT): rtl/x4_input.sv rtl/x4_quant.sv tests/input.cpp
	mkdir -p build/input
	$(V) -Wall --cc --exe --build -j $(JOBS) --Mdir build/input --top-module x4_input rtl/x4_input.sv rtl/x4_quant.sv $(abspath tests/input.cpp)
input-test: $(INPUT)
	$(INPUT)
check: lint sim quant input-test uart-test dot-test
	$(PY) tests/verify.py
synth:
	mkdir -p build
	$(PY) tools/synth.py >build/synthesis.log 2>&1
	cat build/cells.txt
quick:
	$(PY) quickcheck.py
clean:
	rm -rf build

UART_TICKS ?= 8
SER = build/serial$(UART_TICKS)/Vx4_uart
.PHONY: serial uart-test board
$(SER): $(RTL) rtl/files.f rtl/rst_sync.sv rtl/x4_uart.sv tests/serial.cpp
	mkdir -p build/serial$(UART_TICKS)
	$(V) -Wall -f rtl/files.f rtl/rst_sync.sv rtl/x4_uart.sv --top-module x4_uart -GBIT_TICKS=$(UART_TICKS) -CFLAGS "-DUART_TICKS=$(UART_TICKS)" --cc --exe --build -j $(JOBS) --Mdir build/serial$(UART_TICKS) $(abspath tests/serial.cpp)
serial: $(SER)
uart-test: serial
	$(PY) tests/uart_test.py $(SER)
board:
	PY=$(PY) sh tools/board.sh

DOT = build/dot/Vx4_dot
.PHONY: dot-test dot-synth
$(DOT): rtl/x4_dot.sv tests/dot.cpp
	mkdir -p build/dot
	$(V) -Wall --cc --exe --build -j $(JOBS) --Mdir build/dot --top-module x4_dot rtl/x4_dot.sv $(abspath tests/dot.cpp)
dot-test: $(DOT)
	$(PY) tests/dot_test.py
dot-synth:
	mkdir -p build
	$(PY) tools/dot_synth.py >build/dot_synth.log 2>&1
	cat build/dot_cells.txt

.PHONY: board-bench lab
board-bench: serial
	$(PY) tests/board_bench.py $(SER)
lab:
	$(PY) tools/lab.py
