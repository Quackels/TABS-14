
`default_nettype none

module tabs_regfile (
    input  wire        clk,
    input  wire        rst_n,

    // Write port
    input  wire        we,
    input  wire [2:0]  wr_addr,
    input  wire [15:0] wr_data,

    // Read port A
    input  wire [2:0]  rd_addr_a,
    output wire [15:0] rd_data_a,

    // Read port B
    input  wire [2:0]  rd_addr_b,
    output wire [15:0] rd_data_b
);

    wire [15:0] registers [0:7];
    wire [7:0] write_enable;

    genvar i;

    generate
        for (i = 0; i < 8; i = i + 1) begin : reg_bank

            assign write_enable[i] =
                we && (wr_addr == i[2:0]);

            tabs_register #(
                .WIDTH(16)
            ) reg_inst (
                .clk(clk),
                .rst_n(rst_n),
                .we(write_enable[i]),
                .d(wr_data),
                .q(registers[i])
            );

        end
    endgenerate

    assign rd_data_a = registers[rd_addr_a];
    assign rd_data_b = registers[rd_addr_b];

endmodule
