// Drive the external memory handshake only. Stress stalled reads and writes.
#include "Vraitul_x4.h"
#include "verilated.h"
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <random>
#include <string>
#include <vector>
using Word = uint64_t;
Vraitul_x4 d;
void check(bool x, const char *why) {
  if (!x) {
    std::fprintf(stderr, "FAIL %s\n", why);
    std::exit(2);
  }
}
void tick() {
  d.clk = 0;
  d.eval();
  d.clk = 1;
  d.eval();
  d.clk = 0;
  d.eval();
}
void reset() {
  d.start = 0;
  d.mem_ready = 0;
  d.mem_error = 0;
  d.rst_n = 0;
  tick();
  tick();
  check(!d.busy && !d.done && !d.resident && !d.mem_valid, "reset");
  d.rst_n = 1;
  tick();
}
int main(int argc, char **argv) {
  Verilated::commandArgs(argc, argv);
  check(argc == 10,
        "input output count format dual warm wait_seed error_transfer base");
  unsigned count = std::stoul(argv[3]), format = std::stoul(argv[4]),
           mode = std::stoul(argv[5]);
  unsigned warm = std::stoul(argv[6]), seed = std::stoul(argv[7]),
           fail = std::stoul(argv[8]), base = std::stoul(argv[9]);
  std::ifstream f(argv[1], std::ios::binary | std::ios::ate);
  check(f.good() && f.tellg() > 0 && size_t(f.tellg()) % 8 == 0, "input");
  std::vector<Word> ram(size_t(f.tellg()) / 8);
  f.seekg(0);
  check(bool(f.read(reinterpret_cast<char *>(ram.data()), ram.size() * 8)),
        "read");
  const auto initial = ram;
  std::mt19937 rng(seed);
  reset();
  // A cancelled job must discard partial parameter writes.
  if (warm == 3) {
    d.start = 1;
    d.base = base;
    d.count = 1;
    d.format_in = 0;
    d.reuse = 0;
    d.dual = 1;
    tick();
    d.start = 0;
    d.mem_ready = 1;
    d.mem_rdata = ram[0];
    tick();
    for (int j = 0; j < 20; j++)
      tick();
    reset();
  }
  for (unsigned pass = 0; pass < (warm == 1 || warm == 4 ? 2u : 1u); ++pass) {
    d.start = 1;
    d.dual = mode;
    d.reuse = (pass || warm == 2 || warm == 3);
    d.format_in = format;
    d.count = pass == 0 && (warm == 1 || warm == 4) ? 1 : count;
    d.base = base + (warm == 4 && pass);
    const unsigned n = d.count;
    d.mem_ready = 0;
    d.mem_error = 0;
    tick();
    d.start = 0;
    unsigned clocks = 0, reads = 0, writes = 0, stalls = 0;
    bool held = false, held_write = false;
    unsigned held_addr = 0;
    Word held_data = 0;
    while (d.busy) {
      check(!d.done, "premature done");
      if (held)
        check(d.mem_valid && d.mem_write == held_write &&
                  d.mem_addr == held_addr && d.mem_wdata == held_data,
              "unstable request");
      bool request = d.mem_valid;
      // Reconstruct the exact address independently of the RTL pointer.
      // Include held requests and the transfer that reports a bus fault.
      if (request) {
        unsigned params = pass ? 0 : 409;
        unsigned words = format ? 16 : 8;
        unsigned expected;
        if (d.mem_write)
          expected = 512 + 16 * (n + writes / 13) + writes % 13;
        else if (reads < params)
          expected = reads;
        else
          expected = 512 + 16 * ((reads - params) / words) + (reads - params) % words;
        check(d.mem_addr == base + expected, "incorrect request sequence");
      }
      bool ready = !seed || rng() % 5 > 1;
      d.mem_ready = ready;
      d.mem_error = 0;
      d.mem_rdata = (Word(rng()) << 32) | rng();
      d.start = (clocks == 1 || clocks == 434);
      held = request && !ready;
      held_write = d.mem_write;
      held_addr = d.mem_addr;
      held_data = d.mem_wdata;
      if (held)
        ++stalls;
      if (request && ready) {
        check(d.mem_addr >= base && d.mem_addr - base < ram.size(),
              "out-of-range memory request");
        unsigned addr = d.mem_addr - base;
        bool error = fail != 0 && reads + writes + 1 == fail;
        d.mem_error = error;
        if (d.mem_write) {
          ++writes;
          check(addr >= 512 + 16 * n && addr < 512 + 32 * n && (addr & 15) < 13,
                "illegal result store");
          if (!error)
            ram[addr] = d.mem_wdata;
        } else {
          ++reads;
          check(addr < 409 || (addr >= 512 && addr < 512 + 16 * n),
                "bad read address");
          if (pass)
            check(addr >= 512, "warm parameter fetch");
          d.mem_rdata = ram[addr];
        }
      }
      tick();
      check(++clocks < 100000000, "lost completion");
    }
    d.start = 0;
    check(d.done && !d.mem_valid, "completion");
    check(d.cycles == clocks && d.reads == reads && d.writes == writes &&
              d.stalls == stalls,
          "external counters");
    check(clocks == reads + writes + stalls + d.compute_cycles,
          "cycle accounting");
    std::printf("%u %u %u %u %u %u %u\n", unsigned(d.fault), clocks, reads,
                writes, stalls, unsigned(d.compute_cycles),
                unsigned(d.resident));
    if (pass == 0 && (warm == 1 || warm == 4)) {
      check(!d.fault && d.resident, "model cache not ready");
      ram = initial;
      for (unsigned j = 0; j < 409; j++)
        ram[j] = 0;
    }
  }
  std::ofstream out(argv[2], std::ios::binary);
  out.write(reinterpret_cast<const char *>(ram.data()), ram.size() * 8);
  check(bool(out), "write output");
  d.final();
}
