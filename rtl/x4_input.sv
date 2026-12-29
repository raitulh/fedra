// One accepted LOAD beat per clock. Format is fixed for the entire job.
// INT8 writes at t+1. Each FP pair writes at t+4 relative to its odd beat.
// The last write overlaps bias issue, before the first feature is consumed.
module x4_input(
    input logic clk, rst_n, abort_load, accept,
    input logic [1:0] fmt,
    input logic which,
    input logic [3:0] offset,
    input logic [63:0] data,
    output logic [1:0] feature_we,
    output logic [2:0] feature_word,
    output logic [63:0] feature_data
);
    typedef struct packed {
        logic core;
        logic [3:0] index;
    } tag_t;
    tag_t tag [0:3];
    logic [3:0] valid;
    logic [63:0] raw;
    logic [31:0] converted, low;

    // Capture RAM data before any conversion. A stall inserts a bubble,
    // never a replay of the held request. No payload reset is needed.
    always_ff @(posedge clk) begin
        if (!rst_n || abort_load) valid <= 0;
        else valid <= {valid[2:0],accept};
        if (accept) begin
            raw <= data;
            tag[0] <= '{core:which, index:offset};
        end
        for (int i=1; i<=3; i++) tag[i] <= tag[i-1];
    end
    for (genvar i=0; i<4; i++) begin: convert
        x4_quant cv(.clk,.bits(raw[i*16+:16]),.bf16(fmt==2),.value(converted[i*8+:8]));
    end

    // LOAD always starts with an even index and issues in order. Save the
    // low half until its matching odd beat, even across arbitrary stalls.
    always_ff @(posedge clk) begin
        if (valid[3] && !tag[3].index[0]) low <= converted;
    end
    always_comb begin
        feature_we = 0;
        if (fmt==0) begin
            feature_word = tag[0].index[2:0];
            feature_data = raw;
            if (rst_n && !abort_load && valid[0]) feature_we[tag[0].core] = 1;
        end else begin
            feature_word = tag[3].index[3:1];
            feature_data = {converted,low};
            if (rst_n && !abort_load && valid[3] && tag[3].index[0])
                feature_we[tag[3].core] = 1;
        end
    end
endmodule
