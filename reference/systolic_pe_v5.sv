// Output-stationary INT8 MAC processing element.
// No reset on datapath registers: `clear` initializes them before each tile.
module systolic_pe (
    input  logic               clk,
    input  logic               clear,
    input  logic               en,
    input  logic signed [7:0]  a_in,
    input  logic signed [7:0]  b_in,
    output logic signed [7:0]  a_out,
    output logic signed [7:0]  b_out,
    output logic signed [31:0] acc
);
    logic signed [15:0] product;
    assign product = a_in * b_in;

    always_ff @(posedge clk) begin
        if (clear) begin
            a_out <= '0;
            b_out <= '0;
            acc   <= '0;
        end else if (en) begin
            a_out <= a_in;
            b_out <= b_in;
            acc   <= acc + 32'(product);
        end
    end
endmodule
