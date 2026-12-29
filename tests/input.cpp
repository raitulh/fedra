// Check the feature RAM write port before each active edge. Use signed
// powers of two so the expected bytes are independent of the RTL rounder.
#include "Vx4_input.h"
#include "verilated.h"
#include <cstdint>
#include <cstdio>
#include <deque>
#include <stdexcept>

struct Write {
  unsigned cycle, mask, index;
  uint64_t data;
};

int main(int argc, char **argv) {
  Verilated::commandArgs(argc, argv);
  Vx4_input dut;
  std::deque<Write> pending;
  unsigned cycle = 0, writes = 0;
  uint32_t low = 0;
  auto step = [&](int beat = -1, bool reset = false, bool abort_load = false) {
    const bool fp = dut.fmt != 0;
    dut.rst_n = !reset;
    dut.abort_load = abort_load;
    dut.accept = beat >= 0;
    dut.which = beat < 0 ? cycle % 2 : beat / (fp ? 16 : 8);
    dut.offset = beat < 0 ? cycle % 16 : beat % (fp ? 16 : 8);
    dut.data = ~uint64_t(cycle); // poison on stalls
    if (reset || abort_load)
      pending.clear();
    if (beat >= 0) {
      const unsigned mask = 1u << dut.which;
      if (!fp) {
        dut.data = UINT64_C(0x807f01ff31592460) ^ (uint64_t(beat) << 24);
        pending.push_back({cycle + 1, mask, dut.offset, dut.data});
      } else {
        uint32_t half = 0;
        dut.data = 0;
        for (unsigned lane = 0; lane < 4; ++lane) {
          unsigned k = beat * 4 + lane, e = k % 7, neg = (k / 7) % 2;
          unsigned bits = dut.fmt == 1 ? (15 + e) << 10 : (127 + e) << 7;
          dut.data |= uint64_t((neg << 15) | bits) << (16 * lane);
          half |= uint32_t(uint8_t((neg ? -1 : 1) * (1 << e))) << (8 * lane);
        }
        if (!(beat & 1))
          low = half;
        else
          pending.push_back({cycle + 4, mask, unsigned(dut.offset) / 2,
                             (uint64_t(half) << 32) | low});
      }
    }
    dut.clk = 0;
    dut.eval();
    if (!pending.empty() && pending.front().cycle == cycle) {
      auto w = pending.front();
      if (dut.feature_we != w.mask || dut.feature_word != w.index ||
          dut.feature_data != w.data)
        throw std::runtime_error("missing, mistimed or misdirected feature");
      pending.pop_front();
      ++writes;
    } else if (dut.feature_we)
      throw std::runtime_error("unexpected feature write");
    dut.clk = 1;
    dut.eval();
    ++cycle;
  };

  step(-1, true);
  for (int fmt : {0, 1, 2}) {
    dut.fmt = fmt;
    for (bool stalled : {false, true}) {
      for (int i = 0; i < (fmt ? 32 : 16); ++i) {
        if (stalled)
          for (int n = (i * 5) % 9; n > 0; --n)
            step();
        step(i);
      }
      for (int i = 0; i < 6; ++i)
        step();
    }
    // Cancel partial pairs, full pipes and writes due on the flush edge.
    for (bool reset : {false, true})
      for (int depth = 1; depth <= 5; ++depth) {
        for (int i = 0; i < depth; ++i)
          step(i);
        step(-1, reset, !reset);
        for (int i = 0; i < 5; ++i)
          step();
      }
  }
  if (!pending.empty())
    throw std::runtime_error("pipeline did not drain");
  dut.final();
  std::printf("PASS input pipeline, %u checked writes over %u clocks\n", writes, cycle);
}
