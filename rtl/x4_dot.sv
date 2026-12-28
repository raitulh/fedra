// Optional streaming floating point dot product IP. Independent of x4_uart.
// Each accepted pair may use binary16 or bfloat16. Assert last on the final
// pair (up to 65535 pairs). The sum is exact in units of 2^-266, then rounded
// once to binary32 (nearest, ties to even). Exact cancellation produces +0.
module x4_dot (
    input logic clk, rst_n,
    input logic in_valid, bf16, last,
    input logic [15:0] a, b,
    output logic in_ready, out_valid, length_error,
    input logic out_ready,
    output logic [31:0] result
);
    typedef enum logic [2:0] {ACCEPT, ADD, SIGN, MAGNITUDE, ALIGN, ROUND, HOLD} phase_t;
    phase_t phase;
    logic [543:0] sum;
    logic [15:0] count;
    logic [9:0] top_bit;
    logic [4:0] limb, first;
    logic [63:0] addend;
    logic negative, carry, finish, neg_result, nan_seen, plus_inf, minus_inf;
    wire [7:0] ea=bf16 ? a[14:7] : {3'd0,a[14:10]};
    wire [7:0] eb=bf16 ? b[14:7] : {3'd0,b[14:10]};
    wire [10:0] ma=bf16 ? {3'd0,|ea,a[6:0]} : {|ea,a[9:0]};
    wire [10:0] mb=bf16 ? {3'd0,|eb,b[6:0]} : {|eb,b[9:0]};
    wire special_a=ea==(bf16 ? 8'd255 : 8'd31);
    wire special_b=eb==(bf16 ? 8'd255 : 8'd31);
    wire nan_a=special_a && (bf16 ? |a[6:0] : |a[9:0]);
    wire nan_b=special_b && (bf16 ? |b[6:0] : |b[9:0]);
    wire bad=nan_a || nan_b || (special_a && mb==0) || (special_b && ma==0);
    wire sign_p=a[15]^b[15];
    wire [8:0] power_sum={1'b0,ea==0 ? 8'd1 : ea}+{1'b0,eb==0 ? 8'd1 : eb};
    wire [8:0] pos=bf16 ? power_sum-9'd2 : power_sum+9'd216;
    wire [21:0] product=ma*mb;
    // Rotate one limb per clock. Subtraction complements even the padding
    // words and seeds the carry with one, so sign extension is exact.
    wire [31:0] word_in=limb<first ? 0 : addend[31:0];
    wire [31:0] x=(phase==MAGNITUDE) ? ~sum[31:0] : sum[31:0];
    wire [31:0] y=(phase==MAGNITUDE) ? 0 : word_in ^ {32{negative}};
    wire [32:0] partial={1'b0,x}+{1'b0,y}+33'(carry);
    wire increment=sum[519] && (sum[520] || |sum[518:0]);
    wire [7:0] exp_field=sum[543] ? 8'(top_bit-10'd139) : 0;
    wire [30:0] rounded={exp_field,sum[542:520]}+31'(increment);
    assign in_ready=rst_n && phase==ACCEPT;
    assign out_valid=rst_n && phase==HOLD;

    always_ff @(posedge clk) begin
        if (!rst_n) begin
            phase<=ACCEPT;sum<=0;count<=0;result<=0;length_error<=0;
            nan_seen<=0;plus_inf<=0;minus_inf<=0;
            top_bit<=0;limb<=0;first<=0;addend<=0;carry<=0;
            negative<=0;finish<=0;neg_result<=0;
        end else case(phase)
            ACCEPT: if (in_valid) begin
                if (count==65534 && !last) begin
                    length_error<=1;result<=32'h7fc00000;phase<=HOLD;
                end else begin
                    finish<=last;
                    count<=count+1'b1;
                    if (special_a || special_b) begin
                        if (bad) nan_seen<=1;
                        else if (sign_p) minus_inf<=1;
                        else plus_inf<=1;
                        if (last) phase<=SIGN;
                    end else begin
                        first<={1'b0,pos[8:5]};
                        addend<={42'd0,product}<<pos[4:0];
                        limb<=0;negative<=sign_p;carry<=sign_p;phase<=ADD;
                    end
                end
            end
            ADD, MAGNITUDE: begin
                sum<={partial[31:0],sum[543:32]};
                carry<=partial[32];
                if (limb>=first) addend<={32'd0,addend[63:32]};
                limb<=limb+1'b1;
                if (limb==16) begin
                    if (phase==MAGNITUDE) phase<=ALIGN;
                    else phase<=finish ? SIGN : ACCEPT;
                end
            end
            SIGN: begin
                phase<=HOLD;
                if (nan_seen || (plus_inf && minus_inf)) result<=32'h7fc00000;
                else if (plus_inf || minus_inf) result<={minus_inf,31'h7f800000};
                else if (sum==0) result<=0;
                else begin
                    neg_result<=sum[543];top_bit<=543;
                    if (sum[543]) begin phase<=MAGNITUDE;limb<=0;carry<=1;end
                    else phase<=ALIGN;
                end
            end
            ALIGN: begin
                if (sum[543] || top_bit==140) phase<=ROUND;
                else if (sum[543:512]==0 && top_bit>=172) begin
                    sum<=sum<<32;top_bit<=top_bit-10'd32;
                end else begin sum<=sum<<1;top_bit<=top_bit-1'b1;end
            end
            ROUND: begin
                result<=top_bit>=394 ? {neg_result,31'h7f800000} : {neg_result,rounded};
                phase<=HOLD;
            end
            HOLD: if (out_ready) begin
                phase<=ACCEPT;sum<=0;count<=0;nan_seen<=0;
                plus_inf<=0;minus_inf<=0;length_error<=0;
            end
            default: phase<=ACCEPT;
        endcase
    end
endmodule
