`default_nettype none

module tabs_imem #(
    parameter DEPTH = 256
)(
    input  wire        clk,
    input  wire        rst_n,

    // Programming interface
    input  wire        wr_en,
    input  wire [7:0]  wr_addr,
    input  wire [31:0] wr_data,

    // Instruction fetch interface
    input  wire [7:0]  rd_addr,
    output wire [31:0] rd_data,
    output wire        rd_valid
);

    localparam ADDR_BITS =
        (DEPTH > 1) ? $clog2(DEPTH) : 1;

    localparam [8:0] DEPTH_LIMIT = DEPTH;

    // Instruction storage
    reg [31:0] memory [0:DEPTH-1];

    // Tracks which instruction addresses
    // have been programmed.
    reg [DEPTH-1:0] loaded;

    wire wr_in_range;
    wire rd_in_range;
    wire write_allow;

    assign wr_in_range =
        {1'b0, wr_addr} < DEPTH_LIMIT;

    assign rd_in_range =
        {1'b0, rd_addr} < DEPTH_LIMIT;

    assign write_allow =
        rst_n && wr_en && wr_in_range;

    // Synchronous instruction programming
    always @(posedge clk) begin

        if (write_allow)
            memory[wr_addr[ADDR_BITS-1:0]]
                <= wr_data;

    end

    // Track valid instructions
    always @(posedge clk) begin

        if (!rst_n)
            loaded <= {DEPTH{1'b0}};

        else if (write_allow)
            loaded[wr_addr[ADDR_BITS-1:0]]
                <= 1'b1;

    end

    // Asynchronous instruction fetch
    assign rd_valid =
        rst_n && rd_in_range
        && loaded[rd_addr[ADDR_BITS-1:0]];

    assign rd_data = rd_valid
                   ? memory[rd_addr[ADDR_BITS-1:0]]
                   : 32'b0;

endmodule