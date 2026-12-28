// Convert a binary16 or bfloat16 feature to signed INT8.
// Round to nearest with ties to even. Both zero signs and NaNs map to zero.
module x4_quant(input logic [15:0] bits, input logic bf16,
                output logic signed [7:0] value);
    logic [7:0] exponent;
    logic [9:0] fraction;
    logic signed [9:0] power2;
    logic special;
    logic [3:0] shift;
    logic [11:0] significand, integral, half, remainder, rounded;
    always_comb begin
        exponent = bf16 ? bits[14:7] : {3'b0,bits[14:10]};
        fraction = bf16 ? {bits[6:0],3'b0} : bits[9:0];
        special = exponent == (bf16 ? 8'd255 : 8'd31);
        power2 = $signed({2'b00,exponent}) - (bf16 ? 10'sd127 : 10'sd15);
        significand = {2'b01,fraction};
        shift = (power2 >= -1 && power2 < 7) ? 4'(10'sd10-power2) : 4'd1;
        integral = significand >> shift;
        half = 12'd1 << (shift-1);
        remainder = significand & ((12'd1 << shift)-1'b1);
        rounded = integral + 12'(remainder>half || (remainder==half && integral[0]));
        if ((special && |fraction) || power2 < -1) value=0;
        else if (power2>=7 || rounded>=128) value=bits[15] ? 8'sh80 : 8'sd127;
        else value=bits[15] ? -$signed(rounded[7:0]) : $signed(rounded[7:0]);
    end
endmodule
