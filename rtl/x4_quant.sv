// Three register stages, one binary16 or bfloat16 lane per clock.
// The input sequencer tracks validity separately, including bubbles and flushes.
module x4_quant(input logic clk, input logic [15:0] bits, input logic bf16,
                output logic signed [7:0] value);
    wire [7:0] exponent = bf16 ? bits[14:7] : {3'b0,bits[14:10]};
    wire [9:0] fraction = bf16 ? {bits[6:0],3'b0} : bits[9:0];
    wire nan = (exponent == (bf16 ? 8'd255 : 8'd31)) && |fraction;

    // Only unbiased exponents -1 through 6 need rounding. Both formats
    // have (bias - 1) mod 8 == 6, so the alignment distance is just 3 bits.
    logic sign_q, zero_q, sat_q;
    logic [2:0] distance_q;
    logic [10:0] significand_q;
    always_ff @(posedge clk) begin
        sign_q <= bits[15];
        zero_q <= nan || exponent < (bf16 ? 8'd126 : 8'd14);
        sat_q <= exponent >= (bf16 ? 8'd134 : 8'd22);
        distance_q <= exponent[2:0] - 3'd6;
        significand_q <= {1'b1,fraction};
    end

    // Put the units bit at 11. Bit 10 is the guard, bits 9:0 are sticky.
    wire [17:0] aligned = {7'd0,significand_q} << distance_q;
    logic sign_r, zero_r, sat_r, increment_r;
    logic [6:0] magnitude_r;
    always_ff @(posedge clk) begin
        sign_r <= sign_q;
        zero_r <= zero_q;
        sat_r <= sat_q;
        magnitude_r <= aligned[17:11];
        increment_r <= aligned[10] && (aligned[11] || |aligned[9:0]);
    end

    // Round ties to even, then clamp. NaN takes priority over saturation.
    wire [7:0] rounded = {1'b0,magnitude_r} + 8'(increment_r);
    always_ff @(posedge clk) begin
        if (zero_r) value <= 0;
        else if (sat_r || rounded[7]) value <= sign_r ? 8'sh80 : 8'sd127;
        else value <= sign_r ? -$signed(rounded) : $signed(rounded);
    end
endmodule
