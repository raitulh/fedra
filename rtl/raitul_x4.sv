// 64-bit word-addressed ready/valid memory master. Each accepted transfer is
// complete on the accepting edge. Inputs remain stable until mem_ready.
// Up to two independent examples share one weight RAM and sequencer.
module raitul_x4(
    input logic clk,rst_n,start,dual,reuse,
    input logic [1:0] format_in,
    input logic [15:0] count,
    input logic [21:0] base,
    output logic busy,done,resident,
    output logic [3:0] fault,
    output logic [31:0] cycles,reads,writes,stalls,compute_cycles,
    output logic mem_valid,mem_write,
    output logic [21:0] mem_addr,
    output logic [63:0] mem_wdata,
    input logic mem_ready,mem_error,
    input logic [63:0] mem_rdata
);
    typedef enum logic [3:0] {IDLE,HEADER,PARAMS,LOAD,PRIME,RUN,DRAIN,ACCUM,STORE,PICK,SAVE} state_t;
    state_t state;
    logic [63:0] model[0:511],weight_q;
    logic [8:0] param_ix,wptr;
    logic [6:0] pos;
    logic [15:0] left;
    logic [21:0] src,dst,model_base;
    logic [1:0] fmt;
    logic parallel,pair,which,layer;
    logic [5:0] hidden_size;
    logic [4:0] classes,shift;
    logic [3:0] offset,pick;
    logic [1:0] bank;
    logic [1:0] feature_we;
    logic [63:0] readback[2],feature_data;
    logic [2:0] feature_word;
    wire fire=mem_valid && mem_ready;
    wire good=fire && !mem_error;
    wire [22:0] last_exclusive={1'b0,base}+23'd512+{2'b0,count,5'd0};
    wire [2:0] block_id={layer,bank};
    // Each tile has 68 = 64 + 4 beats. The two shifted fields do not overlap.
    wire [8:0] block_addr={block_id,1'b0,block_id,2'b00};
    wire [6:0] last_pos=layer ? {1'b0,hidden_size}+7'd3 : 7'd67;
    assign busy=state!=IDLE;
    x4_input loader(.clk,.rst_n,.abort_load(fire && mem_error),
        .accept(state==LOAD && good),.fmt,.which,.offset,.data(mem_rdata),
        .feature_we,.feature_word,.feature_data);
    // Prefetch word 0 during PICK, then advance only on completed stores.
    // Both cores prefetch word 0 again at the core boundary (word 12).
    wire [3:0] read_word = (state==SAVE && offset!=12) ? offset+1'b1 : 4'd0;
    wire read_en = state==PICK || (state==SAVE && good);
    for (genvar j=0;j<2;j++) begin: cores
        x4_core core(.clk,.rst_n,.enable(j==0 || pair),.feature_we(feature_we[j]),
            .feature_word,.feature_data,.issue(state==RUN),.layer,
            .commit(state==STORE),.bank,.pos,.beat(weight_q),.shift,.classes,
            .picking(state==PICK),.pick,.read_en,.read_word,
            .hidden_words(hidden_size[5:3]),.read_data(readback[j]));
    end
    always_comb begin
        mem_valid=rst_n && (state==HEADER || state==PARAMS || state==LOAD || state==SAVE);
        mem_write=state==SAVE;
        mem_wdata=0;
        if (state==SAVE) mem_wdata=readback[which];
    end

    // Register the next request address. Advance only on accepted beats,
    // skipping padding at each 16-word slot boundary. Unused while invalid.
    always_ff @(posedge clk) begin
        if (!rst_n) mem_addr<=0;
        else case (state)
            IDLE: if (start) mem_addr<=reuse ? base+22'd512 : base;
            HEADER: if (good) mem_addr<=model_base+22'd1;
            PARAMS: if (good) mem_addr<=param_ix==407 ? src : mem_addr+22'd1;
            LOAD: if (good) begin
                if (offset==(fmt==0 ? 7 : 15)) mem_addr<=src+22'd16;
                else mem_addr<=mem_addr+22'd1;
            end
            PICK: mem_addr<=dst;
            SAVE: if (good) begin
                if (offset!=12) mem_addr<=mem_addr+22'd1;
                else if (!which && pair) mem_addr<=dst+22'd16;
                else mem_addr<=src+(pair ? 22'd32 : 22'd16);
            end
            default: ;
        endcase
    end
    always_ff @(posedge clk) begin
        if (state==PARAMS && good) model[param_ix]<=mem_rdata;
        weight_q<=model[state==PRIME ? block_addr : wptr];
    end
    always_ff @(posedge clk) begin
        if (!rst_n) begin
            state<=IDLE; done<=0;resident<=0;fault<=0;cycles<=0;reads<=0;
            writes<=0;stalls<=0;compute_cycles<=0;
            model_base<=0;param_ix<=0;wptr<=0;pos<=0;left<=0;src<=0;dst<=0;
            parallel<=0;which<=0;pair<=0;layer<=0;offset<=0;fmt<=0;
            bank<=0;hidden_size<=0;classes<=0;shift<=0;pick<=0;
        end else if (state==IDLE) begin
            if (start) begin
                cycles<=0;reads<=0;writes<=0;stalls<=0;compute_cycles<=0;
                fault<=0;done<=0;offset<=0;which<=0;
                if (count==0 || format_in==3 || last_exclusive>23'd4194304) begin
                    done<=1;fault<=1;
                end else if (reuse && (!resident || base!=model_base)) begin
                    done<=1;fault<=2;
                end else begin
                    src<=base+22'd512;
                    dst<=base+22'd512+{2'd0,count,4'd0};
                    left<=count;fmt<=format_in;parallel<=dual;
                    pair<=dual && count>=2;
                    if (reuse) state<=LOAD;
                    else begin
                        resident<=0;model_base<=base;state<=HEADER;
                    end
                end
            end
        end else begin
            cycles<=cycles+1'b1;
            if (mem_valid && !mem_ready) stalls<=stalls+1'b1;
            if (fire && !mem_write) reads<=reads+1'b1;
            if (fire && mem_write) writes<=writes+1'b1;
            if (state>=PRIME && state<=PICK) compute_cycles<=compute_cycles+1'b1;
            if (fire && mem_error) begin
                done<=1;fault<=4;state<=IDLE;resident<=0;
            end else case (state)
                HEADER: if (good) begin
                    if (mem_rdata[63:24]!=40'h58344d4c01 ||
                        mem_rdata[23:16]==0 || mem_rdata[23:16]>16 ||
                        mem_rdata[15:8]==0 || mem_rdata[15:8]>32 ||
                        |mem_rdata[10:8] || mem_rdata[7:0]>31) begin
                        fault<=3;done<=1;state<=IDLE;
                    end else begin
                        classes<=mem_rdata[20:16];hidden_size<=mem_rdata[13:8];
                        shift<=mem_rdata[4:0];param_ix<=0;state<=PARAMS;
                    end
                end
                PARAMS: if (good) begin
                    if (param_ix==407) begin resident<=1;state<=LOAD;end
                    else param_ix<=param_ix+1'b1;
                end
                LOAD: if (good) begin
                    if (offset==(fmt==0 ? 7 : 15)) begin
                        offset<=0;
                        if (!which && pair) which<=1;
                        else begin
                            which<=0;layer<=0;bank<=0;state<=PRIME;
                        end
                    end else offset<=offset+1'b1;
                end
                PRIME: begin
                    // Launch the synchronous RAM read for bias beat zero.
                    pos<=0;state<=RUN;
                    wptr<=block_addr+9'd1;
                end
                RUN: begin
                    wptr<=wptr+1'b1;
                    if (pos==last_pos) state<=DRAIN;
                    else pos<=pos+1'b1;
                end
                DRAIN: state<=ACCUM;
                ACCUM: state<=STORE;
                STORE: begin
                    if (!layer && {1'b0,bank}+3'd1==hidden_size[5:3]) begin
                        layer<=1;bank<=0;state<=PRIME;
                    end else if (layer && (classes<=8 || bank==1)) begin
                        pick<=0;state<=PICK;
                    end else begin bank<=bank+1'b1;state<=PRIME;end
                end
                PICK: begin
                    if ({1'b0,pick}+5'd1==classes) begin state<=SAVE;offset<=0;which<=0;end
                    else pick<=pick+1'b1;
                end
                SAVE: if (good) begin
                    if (offset==12) begin
                        offset<=0;
                        if (!which && pair) which<=1;
                        else if (left==(pair ? 16'd2 : 16'd1)) begin
                            state<=IDLE;done<=1;
                        end else begin
                            which<=0;left<=left-(pair ? 16'd2 : 16'd1);
                            src<=src+(pair ? 22'd32 : 22'd16);
                            dst<=dst+(pair ? 22'd32 : 22'd16);
                            pair<=parallel && left>=4;
                            state<=LOAD;
                        end
                    end else offset<=offset+1'b1;
                end
                default: begin fault<=5;state<=IDLE;done<=1;resident<=0;end
            endcase
        end
    end
endmodule
