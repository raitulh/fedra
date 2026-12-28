#include "Vx4_dot.h"
#include <cassert>
#include <cstdio>
#include <cstdlib>
Vx4_dot d;
void step() {
  d.clk = 0;
  d.eval();
  d.clk = 1;
  d.eval();
}
int main() {
  d.rst_n = 0;
  d.in_valid = 0;
  d.out_ready = 0;
  step();
  d.rst_n = 1;
  step();
  unsigned n, a, b, bf, last;
  unsigned cnt = 0;
  while (std::scanf("%u", &n) == 1) {
    for (unsigned i = 0; i < n; i++) {
      if (std::scanf("%u%u%u%u", &bf, &a, &b, &last) != 4)
        return 2;
      unsigned timeout = 128;
      while (!d.in_ready && --timeout)
        step();
      if (!timeout || d.out_valid)
        return 3;
      if ((++cnt % 9) == 0)
        step();
      d.in_valid = 1;
      d.bf16 = bf;
      d.a = a;
      d.b = b;
      d.last = last;
      step();
      d.in_valid = 0;
    }
    unsigned timeout = 250;
    while (!d.out_valid && --timeout)
      step();
    if (!timeout)
      return 4;
    auto saved = d.result;
    for (int i = 0; i < 5; i++) {
      step();
      if (!d.out_valid || d.in_ready || d.result != saved)
        return 5;
    }
    std::printf("%u %d\n", saved, d.length_error);
    d.out_ready = 1;
    step();
    d.out_ready = 0;
    if (d.out_valid || !d.in_ready)
      return 6;
  }
  d.final();
}
