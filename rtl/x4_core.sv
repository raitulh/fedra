// One independent feature vector, eight output lanes and a private activation store.
// The cluster broadcasts one 64-bit weight beat to both cores.
module x4_core(
    input logic clk, rst_n, enable,
    input logic feature_we,
    input logic [2:0] feature_word,
    input logic [63:0] feature_data,
    input logic issue, layer, commit,
    input logic [1:0] bank,
    input logic [6:0] pos,
    input logic [63:0] beat,
    input logic [4:0] shift, classes,
    input logic picking,
    input logic [3:0] pick,
    input logic read_en,
    input logic [2:0] hidden_words,
    input logic [3:0] read_word,
    output logic [63:0] read_data
);
    logic [63:0] inputs_q[8],hidden[4];
    logic signed [31:0] scores[16],acc[8],best;
    logic [3:0] winner, pick_q;
    logic signed [31:0] candidate_q;
    logic picking_q;
    logic [63:0] selected_q,beat_q,activated;
    logic signed [7:0] feature_q;
    logic run_q,hidden_we,scale_en;
    logic [3:0] init_q;
    logic [1:0] hidden_bank,scale_bank;

    // Fetch a word one cycle before its byte is needed. At pos=3 we
    // fetch word 0. At pos=4 byte 0 and its weight enter the DSP pipeline.
    wire [2:0] next_word = 3'((pos - 7'd3) >> 3);
    wire [2:0] byte_ix = pos[2:0] - 3'd4;
    always_ff @(posedge clk) begin
        if (feature_we) inputs_q[feature_word]<=feature_data;
        selected_q <= layer ? hidden[next_word[1:0]] : inputs_q[next_word];
        feature_q <= $signed(selected_q[{byte_ix,3'b000}+:8]);
        beat_q <= beat;
        run_q <= enable && issue && pos>=4;
        for (int i=0;i<4;i++) init_q[i] <= enable && issue && pos==7'(i);
    end

    for (genvar j=0;j<8;j++) begin: lane
        x4_pe mac(.clk,.init(init_q[j/2]),.en(run_q),.feature(feature_q),
                  .weight($signed(beat_q[8*j+:8])),
                  .bias($signed(beat_q[32*(j%2)+:32])),.acc(acc[j]));

        // Shift before rounding. An extra zero at bit 0 gives the guard
        // bit for any shift, including zero, without a wide variable add.
        logic [31:0] coarse_q, scaled_q;
        logic sign_q, negative_q;
        always_ff @(posedge clk) begin
            if (commit && !layer && enable) begin
                sign_q <= acc[j][31];
                coarse_q <= {acc[j][30:0],1'b0} >> {shift[4:3],3'b000};
            end
            if (scale_en) begin
                negative_q <= sign_q;
                scaled_q <= coarse_q >> shift[2:0];
            end
        end
        wire [7:0] rounded = {1'b0,scaled_q[7:1]} + 8'(scaled_q[0]);
        assign activated[8*j+:8] = negative_q ? 8'd0 :
            (|scaled_q[31:8] || rounded[7]) ? 8'd127 : rounded;
    end

    always_ff @(posedge clk) begin
        // Complete scaling during PRIME and write at the first bias
        // beat of the next tile, ahead of the word prefetch at pos=3.
        scale_en <= rst_n && enable && commit && !layer;
        scale_bank <= bank;
        hidden_we <= rst_n && scale_en;
        hidden_bank <= scale_bank;
        if (rst_n && hidden_we) hidden[hidden_bank]<=activated;
        if (enable && commit && layer)
            for(int i=0;i<8;i++) scores[{bank[0],i[2:0]}]<=acc[i];
        // Separate the score mux from the signed comparison. The last
        // comparison overlaps SAVE word 0. Winner is read at word 8.
        picking_q <= rst_n && enable && picking;
        if (enable && picking) begin
            pick_q <= pick;
            candidate_q <= scores[pick];
        end
        if (picking_q && (pick_q==0 || candidate_q>best)) begin
            best<=candidate_q;
            winner<=pick_q;
        end
    end
    // Register the padded data before the shared RAM write port.
    always_ff @(posedge clk) begin
        if (read_en) begin
            read_data<=0;
            if (read_word<8) begin
                for(int i=0;i<2;i++)
                    if ({1'b0,read_word[2:0],i[0]}<classes)
                        read_data[32*i+:32]<=scores[{read_word[2:0],i[0]}];
            end else if (read_word==8) read_data<={60'd0,winner};
            else if ((read_word-4'd9)<{1'b0,hidden_words})
                read_data<=hidden[read_word[1:0]-2'd1];
        end
    end
endmodule
