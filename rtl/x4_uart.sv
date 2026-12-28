// A byte-compatible framing layer for the X4 reference board.
// The 8 KiB staging SRAM is distinct from the cluster's model cache.
module x4_uart #(parameter int BIT_TICKS=217)
    (input logic clk,arst_n,rx,output logic tx);
    localparam int W=$clog2(BIT_TICKS+1),TW=$clog2(16*BIT_TICKS+1);
    logic rst_n,busy,done,resident;
    logic [3:0] fault;
    logic [31:0] clocks,reads,writes,stalls,compute;
    logic [55:0] packet;
    wire [7:0] op=packet[7:0];
    wire [15:0] address=packet[23:8];
    wire [31:0] payload=packet[55:24];
    rst_sync sync(.clk,.arst_n,.rst_n);
    typedef enum logic [2:0] {LISTEN,DISPATCH,MEM_READ,MEM_WRITE,WAIT_READ,GO,WAIT_RUN,SEND} state_t;
    state_t state;
    logic valid,wr,pending;
    logic [21:0] mem_addr;
    logic [63:0] mem_data;
    logic [31:0] lo[1024],hi[1024],lo_q,hi_q;
    wire out_of_range=|mem_addr[21:10];
    wire [9:0] word_index=busy ? mem_addr[9:0] : address[10:1];
    wire do_write=valid && wr && !out_of_range;
    wire host_write=state==MEM_WRITE && !busy;
    wire ready=wr || pending;
    always_ff @(posedge clk) begin
        if (!rst_n) pending<=0;
        else pending<=valid && !wr && !pending;
        if (rst_n && (do_write || (host_write && !address[0])))
            lo[word_index]<=busy ? mem_data[31:0] : payload;
        if (rst_n && (do_write || (host_write && address[0])))
            hi[word_index]<=busy ? mem_data[63:32] : payload;
        lo_q<=lo[word_index];
        hi_q<=hi[word_index];
    end
    raitul_x4 soc(.clk,.rst_n,.start(state==GO),.dual(payload[6]),.reuse(payload[7]),
        .format_in(payload[5:4]),.count({12'd0,payload[3:0]}+16'd1),.base(22'd0),
        .busy,.done,.fault,.resident,.cycles(clocks),.reads,.writes,.stalls,.compute_cycles(compute),
        .mem_valid(valid),.mem_write(wr),.mem_addr,.mem_wdata(mem_data),
        .mem_ready(ready),.mem_error(out_of_range),.mem_rdata({hi_q,lo_q}));
    (* async_reg="true" *) logic [1:0] rx_sync;
    logic [W-1:0] rx_timer;
    logic [3:0] rx_phase;
    logic [7:0] rx_byte;
    logic rx_byte_valid,frame_error;
    always_ff @(posedge clk) begin
        if(!rst_n) begin
            rx_sync<=3;rx_phase<=0;rx_timer<=0;rx_byte_valid<=0;frame_error<=0;rx_byte<=0;
        end else begin
            rx_sync<={rx_sync[0],rx};rx_byte_valid<=0;frame_error<=0;
            if(rx_phase==0) begin
                if(!rx_sync[1]) begin rx_timer<=W'(BIT_TICKS/2-1);rx_phase<=1;end
            end else if(rx_timer!=0) rx_timer<=rx_timer-1'b1;
            else begin
                rx_timer<=W'(BIT_TICKS-1);
                if(rx_phase==1) rx_phase<=rx_sync[1] ? 0 : 2;
                else if(rx_phase==10) begin
                    rx_phase<=0;rx_byte_valid<=rx_sync[1];frame_error<=!rx_sync[1];
                end else begin rx_byte<={rx_sync[1],rx_byte[7:1]};rx_phase<=rx_phase+1'b1;end
            end
        end
    end
    logic [2:0] byte_count,bytes_left;
    logic [TW-1:0] silence;
    logic [47:0] reply;
    logic [3:0] tx_phase;
    logic [W-1:0] tx_timer;
    assign tx=state!=SEND ? 1'b1 : (tx_phase==0 ? 1'b0 :
               (tx_phase==9 ? 1'b1 : reply[{2'b0,tx_phase}-6'd1]));
    always_ff @(posedge clk) begin
        if(!rst_n) begin
            state<=LISTEN;packet<=0;byte_count<=0;silence<=0;
            reply<=0;bytes_left<=0;tx_phase<=0;tx_timer<=0;
        end else case(state)
            LISTEN: begin
                if(frame_error) begin byte_count<=0;silence<=0;end
                else if(rx_byte_valid) begin
                    silence<=0;
                    if(byte_count==0) begin if(rx_byte==8'ha5) byte_count<=1;end
                    else begin
                        packet<={rx_byte,packet[55:8]};byte_count<=byte_count+1'b1;
                        if(byte_count==7) state<=DISPATCH;
                    end
                end else if(byte_count!=0) begin
                    if(silence==TW'(16*BIT_TICKS-1)) begin byte_count<=0;silence<=0;end
                    else silence<=silence+1'b1;
                end
            end
            DISPATCH: begin
                tx_timer<=W'(BIT_TICKS-1);tx_phase<=0;bytes_left<=6;
                reply<={32'd0,8'h80,8'h5a};state<=SEND;
                case(op)
                    "W": if(address<2048) state<=MEM_WRITE;
                    "R": if(address<2048) state<=MEM_READ;
                    "G": if (payload[31:8]==0) state<=GO;
                    "I": reply<={32'h58340102,8'd0,8'h5a};
                    "S": case(address)
                        0: reply<={clocks,8'd0,8'h5a};
                        1: reply<={reads,8'd0,8'h5a};
                        2: reply<={writes,8'd0,8'h5a};
                        3: reply<={stalls,8'd0,8'h5a};
                        4: reply<={compute,8'd0,8'h5a};
                        5: reply<={31'd0,resident,8'd0,8'h5a};
                        default: ;
                    endcase
                    default: ;
                endcase
            end
            MEM_WRITE: begin reply<={payload,8'd0,8'h5a};state<=SEND;end
            MEM_READ: state<=WAIT_READ;
            WAIT_READ: begin reply<={address[0] ? hi_q : lo_q,8'd0,8'h5a};state<=SEND;end
            GO: state<=WAIT_RUN;
            WAIT_RUN: if(done && !busy) begin reply<={clocks,4'd0,fault,8'h5a};state<=SEND;end
            SEND: begin
                if(tx_timer!=0) tx_timer<=tx_timer-1'b1;
                else begin
                    tx_timer<=W'(BIT_TICKS-1);
                    if(tx_phase<9) tx_phase<=tx_phase+1'b1;
                    else begin
                        tx_phase<=0;reply<={8'd0,reply[47:8]};bytes_left<=bytes_left-1'b1;
                        if(bytes_left==1) state<=LISTEN;
                    end
                end
            end
            default: state<=LISTEN;
        endcase
    end
endmodule
