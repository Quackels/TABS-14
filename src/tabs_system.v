`default_nettype none

module tabs_system #(
    parameter IMEM_DEPTH = 256
)(
    input  wire        clk,
    input  wire        rst_n,

    // Program loading interface
    input  wire        prog_we,
    input  wire [7:0]  prog_addr,
    input  wire [31:0] prog_data,
    output wire        prog_ready,

    // Execution control
    input  wire        start,

    // Processor status
    output wire [7:0]  pc,
    output wire [3:0]  flags,
    output wire        halted,
    output wire        fault,
    output wire        retire
);

    localparam [8:0] DEPTH_LIMIT = IMEM_DEPTH;

    wire [31:0] fetched_instr;
    wire        fetch_valid;

    wire [31:0] cpu_instr;
    wire        program_write;
    wire        cpu_start;

    // Only allow programming while halted
    // and not in a fault state.
    assign prog_ready =
        rst_n && halted && !fault
        && ({1'b0, prog_addr} < DEPTH_LIMIT);

    assign program_write =
        prog_we && prog_ready;

    // Programming takes priority over startup.
    assign cpu_start = start && !prog_we;

    // Invalid or unloaded addresses generate
    // a reserved instruction, causing a fault.
    assign cpu_instr = fetch_valid
                     ? fetched_instr
                     : 32'hFC000000;

    // Instruction memory
    tabs_imem #(
        .DEPTH(IMEM_DEPTH)
    ) instruction_memory (
        .clk(clk),
        .rst_n(rst_n),

        .wr_en(program_write),
        .wr_addr(prog_addr),
        .wr_data(prog_data),

        .rd_addr(pc),
        .rd_data(fetched_instr),
        .rd_valid(fetch_valid)
    );

    // Processor core
    tabs_core cpu (
        .clk(clk),
        .rst_n(rst_n),

        .start(cpu_start),
        .instr_valid(1'b1),

        .instr(cpu_instr),
        .pc(pc),

        .halted(halted),
        .fault(fault),
        .flags(flags),
        .retire(retire)
    );

endmodule