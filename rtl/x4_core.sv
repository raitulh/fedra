// One independent feature vector, eight output lanes and a private activation store.
// The cluster broadcasts one 64-bit weight beat to both cores.
module x4_core(
    input logic clk, enable,
    input logic feature_we,
    input logic [2:0] feature_word,
    input logic [63:0] feature_data,
    input logic issue, layer, add_bias, commit,
    input logic [1:0] bank,
    input logic [6:0] pos,
    input logic [63:0] beat,
    input logic [4:0] shift, classes,
    input logic picking,
    input logic [3:0] pick,
    input logic [3:0] read_word,
    output logic [63:0] read_data
);
    logic [63:0] inputs_q[8],hidden[4];
    logic signed [31:0] scores[16],bias[8],acc[8],biased[8],best;
    logic [3:0] winner;
    logic [5:0] k;
    logic [63:0] selected,activated;
    logic signed [7:0] feature;
    logic run;
    assign k=6'(pos-7'd4);
    assign selected=layer ? hidden[k[4:3]] : inputs_q[k[5:3]];
    assign feature=$signed(selected[{k[2:0],3'b000}+:8]);
    assign run=issue && enable && pos>=4;
    function automatic logic [7:0] relu_scale(input logic signed [31:0] v, input logic [4:0] s);
        logic [32:0] scaled;
        scaled=({1'b0,v}+(s==0 ? 33'd0 : (33'd1 << (s-1)))) >> s;
        if (v[31]) return 0;
        return scaled>127 ? 8'd127 : scaled[7:0];
    endfunction
    for (genvar j=0;j<8;j++) begin: lane
        x4_pe mac(.clk,.clear(issue && pos==0),.en(run),.feature,
                  .weight($signed(beat[8*j+:8])),.acc(acc[j]));
        assign activated[8*j+:8]=relu_scale(biased[j],shift);
    end
    always_ff @(posedge clk) begin
        if (feature_we) inputs_q[feature_word]<=feature_data;
        if (enable && issue && pos<4) begin
            bias[{pos[1:0],1'b0}]<=$signed(beat[31:0]);
            bias[{pos[1:0],1'b1}]<=$signed(beat[63:32]);
        end
        if (enable && add_bias)
            for(int i=0;i<8;i++) biased[i]<=acc[i]+bias[i];
        if (enable && commit) begin
            if (!layer) hidden[bank]<=activated;
            else for(int i=0;i<8;i++)
                scores[{bank[0],i[2:0]}]<=biased[i];
        end
        if (enable && picking && (pick==0 || scores[pick]>best)) begin
            best<=scores[pick];
            winner<=pick;
        end
    end
    always_comb begin
        read_data=0;
        if (read_word<8) begin
            for(int i=0;i<2;i++)
                if ({1'b0,read_word[2:0],i[0]}<classes)
                    read_data[32*i+:32]=scores[{read_word[2:0],i[0]}];
        end else if (read_word==8) read_data={60'd0,winner};
        else if (read_word<13) read_data=hidden[read_word[1:0]-2'd1];
    end
endmodule
