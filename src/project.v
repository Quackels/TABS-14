`default_nettype none

module tt_um_quackels_tabs14 (
    input  wire [7:0] ui_in,
    output wire [7:0] uo_out,

    input  wire [7:0] uio_in,
    output wire [7:0] uio_out,
    output wire [7:0] uio_oe,

    input  wire       ena,
    input  wire       clk,
    input  wire       rst_n
);

    localparam IMEM_DEPTH = 64;

    // Temporary byte-loading interface
    reg [2:0]  byte_count;
    reg [7:0]  program_addr;
    reg [23:0] program_upper;

    wire load_accept;
    wire program_write;
    wire cpu_start;

    // Processor signals
    wire [7:0] pc;
    wire [3:0] flags;
    wire halted;
    wire fault;
    wire prog_ready;
    wire retire;

    assign load_accept =
        ena && rst_n
        && halted && !fault
        && uio_in[0];

    // Fifth byte completes the instruction.
    assign program_write =
        load_accept && (byte_count == 3'd4);

    assign cpu_start =
        ena && uio_in[1]
        && !uio_in[0]
        && (byte_count == 3'd0);

    // Program frame:
    // Address, byte 3, byte 2, byte 1, byte 0

    always @(posedge clk) begin

        if (!rst_n) begin

            byte_count    <= 3'b0;
            program_addr  <= 8'b0;
            program_upper <= 24'b0;

        end

        else if (load_accept) begin

            case (byte_count)

                3'd0: begin
                    program_addr <= ui_in;
                    byte_count   <= 3'd1;
                end

                3'd1: begin
                    program_upper[23:16] <= ui_in;
                    byte_count <= 3'd2;
                end

                3'd2: begin
                    program_upper[15:8] <= ui_in;
                    byte_count <= 3'd3;
                end

                3'd3: begin
                    program_upper[7:0] <= ui_in;
                    byte_count <= 3'd4;
                end

                3'd4: begin
                    byte_count <= 3'd0;
                end

                default: byte_count <= 3'd0;

            endcase
        end
    end

    // Complete programmable processor
    tabs_system #(
        .IMEM_DEPTH(IMEM_DEPTH)
    ) processor (
        .clk(clk),
        .rst_n(rst_n),

        .prog_we(program_write),
        .prog_addr(program_addr),
        .prog_data({program_upper, ui_in}),
        .prog_ready(prog_ready),

        .start(cpu_start),

        .pc(pc),
        .flags(flags),
        .halted(halted),
        .fault(fault),
        .retire(retire)
    );

    // Dedicated outputs: program counter
    assign uo_out = pc;

    // Bidirectional pin configuration
    assign uio_out = {
        flags,
        fault,
        halted,
        2'b00
    };

    assign uio_oe = ena ? 8'hFC : 8'h00;

    wire _unused = &{
        uio_in[7:2],
        prog_ready,
        retire,
        1'b0
    };

endmodule