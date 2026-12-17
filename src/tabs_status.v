`default_nettype none

module tabs_status (
    input  wire       clk,
    input  wire       rst_n,
    input  wire       we,

    input  wire [3:0] flags_in,
    output wire [3:0] flags_out
);

    // Flag order:
    // [3] Zero
    // [2] Negative
    // [1] Carry
    // [0] Overflow

    tabs_register #(
        .WIDTH(4)
    ) status_register (
        .clk(clk),
        .rst_n(rst_n),
        .we(we),
        .d(flags_in),
        .q(flags_out)
    );

endmodule