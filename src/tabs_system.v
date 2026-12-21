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
    output wire        retire,

    // Protocol GPIO interface
    input  wire [4:0] dedicated_in,
    input  wire [7:0] bidir_in,

    output wire [6:0] dedicated_out,
    output wire [7:0] bidir_out,
    output wire [7:0] bidir_oe,
    output wire deadline_pulse,
    output wire fractional_pulse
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

    // Peripheral CSR bus
    wire [7:0]  csr_addr;
    wire [15:0] csr_wdata;
    wire [15:0] csr_rdata;

    wire csr_we;
    wire csr_read_valid;
    wire csr_write_valid;


    // Peripheral address decoding.
    wire gpio_select = (csr_addr[7:4] == 4'h0);
    wire atu_select  = (csr_addr[7:4] == 4'h1);

    wire [15:0] gpio_rdata;
    wire gpio_read_valid;
    wire gpio_write_valid;

    wire [15:0] atu_rdata;
    wire atu_read_valid;
    wire atu_write_valid;

    wire [12:0] gpio_synced;

    assign csr_rdata =
        gpio_select ? gpio_rdata :
        atu_select  ? atu_rdata  : 16'b0;

    assign csr_read_valid =
        (gpio_select && gpio_read_valid)
        || (atu_select && atu_read_valid);

    assign csr_write_valid =
        (gpio_select && gpio_write_valid)
        || (atu_select && atu_write_valid);

    // GPIO peripheral
    tabs_gpio gpio (
        .clk(clk),
        .rst_n(rst_n),

        .dedicated_in(dedicated_in),
        .bidir_in(bidir_in),

        .dedicated_out(dedicated_out),
        .bidir_out(bidir_out),
        .bidir_oe(bidir_oe),

        .input_synced(gpio_synced),

        .csr_we(csr_we && gpio_select),
        .csr_addr(csr_addr),
        .csr_wdata(csr_wdata),

        .csr_rdata(gpio_rdata),
        .csr_read_valid(gpio_read_valid),
        .csr_write_valid(gpio_write_valid)
    );

    // Adaptive Timing Unit
    tabs_atu atu (
        .clk(clk),
        .rst_n(rst_n),

        .gpio_in_sync(gpio_synced),

        .csr_we(csr_we && atu_select),
        .csr_addr(csr_addr),
        .csr_wdata(csr_wdata),

        .csr_rdata(atu_rdata),
        .csr_read_valid(atu_read_valid),
        .csr_write_valid(atu_write_valid),

        .time_now(),
        .deadline_pulse(deadline_pulse),
        .fractional_pulse(fractional_pulse)
    );

    // Processor core
    tabs_core cpu (
        .clk(clk),
        .rst_n(rst_n),

        .start(cpu_start),
        .instr_valid(1'b1),

        .instr(cpu_instr),
        .pc(pc),

        .csr_addr(csr_addr),
        .csr_wdata(csr_wdata),
        .csr_we(csr_we),

        .csr_rdata(csr_rdata),
        .csr_read_valid(csr_read_valid),
        .csr_write_valid(csr_write_valid),

        .halted(halted),
        .fault(fault),
        .flags(flags),
        .retire(retire)
    );

endmodule