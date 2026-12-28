// Pipelined derivative of Tiny NPU v5's output-stationary INT8 MAC.
// A registered product breaks the multiplier-to-accumulator combinational path.
module x4_pe(input logic clk, clear, en,
             input logic signed [7:0] feature, weight,
             output logic signed [31:0] acc);
    logic signed [15:0] product_q;
    logic valid_q;
    always_ff @(posedge clk) begin
        if (clear) begin
            valid_q<=0;
            acc<=0;
        end else begin
            valid_q<=en;
            if (en) product_q<=feature*weight;
            if (valid_q) acc<=acc+32'(product_q);
        end
    end
endmodule
