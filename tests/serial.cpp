#include "Vx4_uart.h"
#include <cstdint>
#include <cstdio>
#include <stdexcept>

static Vx4_uart dut;
constexpr int T = UART_TICKS;

static void step(int n) {
    for (int i = 0; i < n; ++i) {
        dut.clk = 0;
        dut.eval();
        dut.clk = 1;
        dut.eval();
    }
}
static void put_byte(uint8_t byte, bool bad_stop = false, bool last = false) {
    dut.rx = 0;
    step(T);
    for (int i = 0; i < 8; ++i) {
        dut.rx = (byte >> i) & 1;
        step(T);
    }
    dut.rx = !bad_stop;
    step(last ? T / 2 : T);
    dut.rx = 1;
}
static uint8_t receive() {
    int budget = 100000;
    while (dut.tx && --budget) step(1);
    if (!budget) throw std::runtime_error("UART response timeout");
    step(T / 2);
    if (dut.tx) throw std::runtime_error("Missing UART start");
    uint8_t data = 0;
    for (int bit = 0; bit < 8; ++bit) {
        step(T);
        data |= dut.tx << bit;
    }
    step(T);
    if (!dut.tx) throw std::runtime_error("Missing UART stop");
    return data;
}
int main() {
    dut.arst_n = 0;
    dut.rx = 1;
    step(10);
    dut.arst_n = 1;
    step(12);
    // A partial command must expire. A framing error must abort the next one.
    put_byte(0xa5);
    put_byte('W');
    step(22 * T);
    put_byte(0xa5);
    put_byte('R', true);
    step(3 * T);
    uint8_t frame[8], reply[6];
    while (std::fread(frame, 1, sizeof frame, stdin) == sizeof frame) {
        for (int i = 0; i < 8; ++i) put_byte(frame[i], false, i == 7);
        for (auto &byte : reply) byte = receive();
        step(2 * T);
        if (std::fwrite(reply, 1, sizeof reply, stdout) != sizeof reply) return 2;
        std::fflush(stdout);
    }
    dut.final();
    return 0;
}
