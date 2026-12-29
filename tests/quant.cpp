#include "Vx4_quant.h"
#include "verilated.h"
#include <cstdint>
#include <cstdio>
int main(int argc, char **argv) {
  Verilated::commandArgs(argc, argv);
  Vx4_quant dut;
  // Three rising edges from sampling to observing the registered result.
  // Switch formats without a bubble and flush the last two results.
  constexpr unsigned patterns = 2 * 65536, latency = 3;
  for (unsigned i = 0; i < patterns + latency - 1; ++i) {
    dut.bf16 = (i >> 16) & 1;
    dut.bits = i & 0xffff;
    dut.clk = 0;
    dut.eval();
    dut.clk = 1;
    dut.eval();
    if (i >= latency - 1 && std::putchar(int(dut.value)) == EOF)
      return 2;
  }
  dut.final();
  return 0;
}
