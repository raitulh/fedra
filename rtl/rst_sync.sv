// Asynchronous-assert, synchronous-deassert reset synchronizer.
// The whole design uses synchronous active-low resets driven by this block.
module rst_sync #(
    parameter int STAGES = 2
) (
    input  logic clk,
    input  logic arst_n,
    output logic rst_n
);
    logic [STAGES-1:0] sh;
    always_ff @(posedge clk or negedge arst_n) begin
        if (!arst_n) sh <= '0;
        else         sh <= {sh[STAGES-2:0], 1'b1};
    end
    assign rst_n = sh[STAGES-1];
endmodule
