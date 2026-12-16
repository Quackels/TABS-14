
`default_nettype none

module tabs_alu (
    input  wire [15:0] a,
    input  wire [15:0] b,
    input  wire [3:0]  op,

    output reg  [15:0] result,
    output wire        zero,
    output wire        negative,
    output reg         carry,
    output reg         overflow
);

    reg [16:0] extended;

    always @(*) begin

        result   = 16'b0;
        extended = 17'b0;
        carry    = 1'b0;
        overflow = 1'b0;

        case (op)

            // Addition
            4'h0: begin
                extended = {1'b0, a} + {1'b0, b};
                result = extended[15:0];
                carry = extended[16];

                overflow = ~(a[15] ^ b[15])
                           & (a[15] ^ result[15]);
            end

            // Subtraction
            4'h1: begin
                extended = {1'b0, a} - {1'b0, b};
                result = extended[15:0];
                carry = ~extended[16];

                overflow = (a[15] ^ b[15])
                           & (a[15] ^ result[15]);
            end

            4'h2: result = a & b;
            4'h3: result = a | b;
            4'h4: result = a ^ b;
            4'h5: result = ~a;

            // Logical shift left
            4'h6: begin
                result = a << 1;
                carry = a[15];
            end

            // Logical shift right
            4'h7: begin
                result = a >> 1;
                carry = a[0];
            end

            // Move operand B
            4'h8: result = b;

            default: result = 16'b0;

        endcase
    end

    assign zero = (result == 16'b0);
    assign negative = result[15];

endmodule
