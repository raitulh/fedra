// Each lane receives registered operands. Seed the accumulator with its
// bias before the first product. Addition wraps modulo 2^32 in either order.
module x4_pe(input logic clk, init, en,
             input logic signed [31:0] bias,
             input logic signed [7:0] feature, weight,
             output logic signed [31:0] acc);
    logic signed [15:0] product_q;
    logic valid_q;
    always_ff @(posedge clk) begin
        valid_q<=en;
        if (en) product_q<=feature*weight;
        if (init) acc<=bias;
        else if (valid_q) acc<=acc+32'(product_q);
    end
endmodule
