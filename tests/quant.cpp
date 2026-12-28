#include "Vx4_quant.h"
#include "verilated.h"
#include <cstdint>
#include <cstdio>
int main(int argc, char **argv) {
  Verilated::commandArgs(argc, argv);
  Vx4_quant dut;
  for (int b = 0; b < 2; b++) {
    dut.bf16 = b;
    for (unsigned i = 0; i < 65536; i++) {
      dut.bits = i;
      dut.eval();
      if (std::putchar(int(dut.value)) == EOF)
        return 2;
    }
  }
  dut.final();
  return 0;
}
