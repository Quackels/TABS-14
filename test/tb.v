`default_nettype none
`timescale 1ns / 1ps

/* This testbench just instantiates the module and makes some convenient wires
   that can be driven / tested by the cocotb test.py.
*/
module tb ();

  // Dump the signals to a FST file. You can view it with gtkwave or surfer.
  initial begin
    $dumpfile("tb.fst");
    $dumpvars(0, tb);
    #1;
  end

  // Wire up the inputs and outputs:
  reg clk;
  reg rst_n;
  reg ena;
  reg [7:0] ui_in;
  reg [7:0] uio_in;
  wire [7:0] uo_out;
  wire [7:0] uio_out;
  wire [7:0] uio_oe;

  // Replace tt_um_example with your module name:
  tt_um_quackels_tabs14 user_project (
      .ui_in  (ui_in),    // Dedicated inputs
      .uo_out (uo_out),   // Dedicated outputs
      .uio_in (uio_in),   // IOs: Input path
      .uio_out(uio_out),  // IOs: Output path
      .uio_oe (uio_oe),   // IOs: Enable path (active high: 0=input, 1=output)
      .ena    (ena),      // enable - goes high when design is selected
      .clk    (clk),      // clock
      .rst_n  (rst_n)     // not reset
  );

`ifndef GL_TEST

    // Register file control signals
    reg        unit_we;
    reg  [2:0] unit_wr_addr;
    reg  [2:0] unit_rd_a;
    reg  [2:0] unit_rd_b;
    reg [15:0] unit_wr_data;

    wire [15:0] unit_a;
    wire [15:0] unit_b;

    // ALU control and outputs
    reg  [3:0] unit_op;
    wire [15:0] unit_result;

    wire unit_zero;
    wire unit_negative;
    wire unit_carry;
    wire unit_overflow;

    // Select external data or ALU writeback
    reg unit_writeback;

    wire [15:0] unit_write_data;

    assign unit_write_data = unit_writeback
                           ? unit_result
                           : unit_wr_data;

    tabs_regfile unit_regfile (
        .clk(clk),
        .rst_n(rst_n),
        .we(unit_we),
        .wr_addr(unit_wr_addr),
        .wr_data(unit_write_data),
        .rd_addr_a(unit_rd_a),
        .rd_data_a(unit_a),
        .rd_addr_b(unit_rd_b),
        .rd_data_b(unit_b)
    );

    tabs_alu unit_alu (
        .a(unit_a),
        .b(unit_b),
        .op(unit_op),
        .result(unit_result),
        .zero(unit_zero),
        .negative(unit_negative),
        .carry(unit_carry),
        .overflow(unit_overflow)
    );

    // Instruction decoder unit test
    reg  [31:0] dec_instr;

    wire [2:0]  dec_rd;
    wire [2:0]  dec_ra;
    wire [2:0]  dec_rb;
    wire [15:0] dec_imm16;

    wire [3:0]  dec_alu_op;
    wire        dec_use_imm;
    wire        dec_reg_we;
    wire        dec_flags_we;

    wire        dec_branch_en;
    wire [3:0]  dec_branch_cond;
    wire [7:0]  dec_branch_target;

    wire        dec_csr_read_en;
    wire        dec_csr_write_en;
    wire [7:0]  dec_csr_addr;

    wire        dec_wait_imm_en;
    wire        dec_wait_reg_en;
    wire [25:0] dec_wait_count;

    wire        dec_halt;
    wire        dec_illegal;

    tabs_decoder unit_decoder (
        .instr(dec_instr),
        .rd(dec_rd),
        .ra(dec_ra),
        .rb(dec_rb),
        .imm16(dec_imm16),

        .alu_op(dec_alu_op),
        .use_imm(dec_use_imm),
        .reg_we(dec_reg_we),
        .flags_we(dec_flags_we),

        .branch_en(dec_branch_en),
        .branch_cond(dec_branch_cond),
        .branch_target(dec_branch_target),

        .csr_read_en(dec_csr_read_en),
        .csr_write_en(dec_csr_write_en),
        .csr_addr(dec_csr_addr),

        .wait_imm_en(dec_wait_imm_en),
        .wait_reg_en(dec_wait_reg_en),
        .wait_count(dec_wait_count),

        .halt(dec_halt),
        .illegal(dec_illegal)
    );

        // Control flow unit test
    reg        cf_advance;
    reg        cf_branch_en;
    reg  [3:0] cf_cond;
    reg  [7:0] cf_target;

    reg cf_zero;
    reg cf_negative;
    reg cf_carry;
    reg cf_overflow;

    wire       cf_take_branch;
    wire [7:0] cf_pc;

    tabs_branch unit_branch (
        .branch_en(cf_branch_en),
        .branch_cond(cf_cond),
        .zero(cf_zero),
        .negative(cf_negative),
        .carry(cf_carry),
        .overflow(cf_overflow),
        .take_branch(cf_take_branch)
    );

    tabs_pc unit_pc (
        .clk(clk),
        .rst_n(rst_n),
        .advance(cf_advance),
        .take_branch(cf_take_branch),
        .branch_target(cf_target),
        .pc(cf_pc)
    );

      // Integrated CPU core test
    reg core_start;
    reg core_instr_valid;

    reg [31:0] core_instr;

    wire [7:0] core_pc;
    wire [3:0] core_flags;

    wire core_halted;
    wire core_fault;
    wire core_retire;

    tabs_core unit_core (
        .clk(clk),
        .rst_n(rst_n),

        .start(core_start),
        .instr_valid(core_instr_valid),

        .instr(core_instr),
        .pc(core_pc),

        .halted(core_halted),
        .fault(core_fault),
        .flags(core_flags),
        .retire(core_retire),

        .csr_addr(),
        .csr_wdata(),
        .csr_we(),

        .csr_rdata(16'b0),
        .csr_read_valid(1'b0),
        .csr_write_valid(1'b0)
    );

    // Programmable processor test

    reg        sys_start;
    reg        sys_prog_we;
    reg [7:0]  sys_prog_addr;
    reg [31:0] sys_prog_data;

    // 64-instruction configuration
    wire       sys64_ready;
    wire [7:0] sys64_pc;
    wire [3:0] sys64_flags;
    wire       sys64_halted;
    wire       sys64_fault;

    // 256-instruction configuration
    wire       sys256_ready;
    wire [7:0] sys256_pc;
    wire [3:0] sys256_flags;
    wire       sys256_halted;
    wire       sys256_fault;

    // Integrated GPIO test signals
    reg [4:0] sys_gpio_din;
    reg [7:0] sys_gpio_bin;

    wire [6:0] sys_gpio_dout;
    wire [7:0] sys_gpio_bout;
    wire [7:0] sys_gpio_boe;

    tabs_system #(
        .IMEM_DEPTH(64)
    ) unit_system_small (
        .clk(clk),
        .rst_n(rst_n),

        .prog_we(sys_prog_we),
        .prog_addr(sys_prog_addr),
        .prog_data(sys_prog_data),
        .prog_ready(sys64_ready),

        .start(sys_start),

        .pc(sys64_pc),
        .flags(sys64_flags),
        .halted(sys64_halted),
        .fault(sys64_fault),
        .retire(),

        .dedicated_in(sys_gpio_din),
        .bidir_in(sys_gpio_bin),

        .dedicated_out(sys_gpio_dout),
        .bidir_out(sys_gpio_bout),
        .bidir_oe(sys_gpio_boe)
    );

    tabs_system #(
        .IMEM_DEPTH(256)
    ) unit_system_full (
        .clk(clk),
        .rst_n(rst_n),

        .prog_we(sys_prog_we),
        .prog_addr(sys_prog_addr),
        .prog_data(sys_prog_data),
        .prog_ready(sys256_ready),

        .start(sys_start),

        .pc(sys256_pc),
        .flags(sys256_flags),
        .halted(sys256_halted),
        .fault(sys256_fault),
        .retire(),

        .dedicated_in(5'b0),
        .bidir_in(8'b0),

        .dedicated_out(),
        .bidir_out(),
        .bidir_oe()
    );

    // GPIO controller unit test

    reg [4:0] gpio_din;
    reg [7:0] gpio_bin;

    wire [6:0] gpio_dout;
    wire [7:0] gpio_bout;
    wire [7:0] gpio_boe;

    reg        gpio_csr_we;
    reg [7:0]  gpio_csr_addr;
    reg [15:0] gpio_csr_wdata;

    wire [15:0] gpio_csr_rdata;
    wire        gpio_read_valid;
    wire        gpio_write_valid;

    tabs_gpio unit_gpio (
        .clk(clk),
        .rst_n(rst_n),

        .dedicated_in(gpio_din),
        .bidir_in(gpio_bin),

        .dedicated_out(gpio_dout),
        .bidir_out(gpio_bout),
        .bidir_oe(gpio_boe),

        .csr_we(gpio_csr_we),
        .csr_addr(gpio_csr_addr),
        .csr_wdata(gpio_csr_wdata),

        .csr_rdata(gpio_csr_rdata),
        .csr_read_valid(gpio_read_valid),
        .csr_write_valid(gpio_write_valid)
    );

        // Adaptive Timing Unit test

    reg [12:0] atu_gpio_sync;

    reg        atu_csr_we;
    reg [7:0]  atu_csr_addr;
    reg [15:0] atu_csr_wdata;

    wire [15:0] atu_csr_rdata;
    wire        atu_read_valid;
    wire        atu_write_valid;

    wire [31:0] atu_time_now;
    wire atu_deadline_pulse;
    wire atu_fractional_pulse;

    tabs_atu unit_atu (
        .clk(clk),
        .rst_n(rst_n),

        .gpio_in_sync(atu_gpio_sync),

        .csr_we(atu_csr_we),
        .csr_addr(atu_csr_addr),
        .csr_wdata(atu_csr_wdata),

        .csr_rdata(atu_csr_rdata),
        .csr_read_valid(atu_read_valid),
        .csr_write_valid(atu_write_valid),

        .time_now(atu_time_now),
        .deadline_pulse(atu_deadline_pulse),
        .fractional_pulse(atu_fractional_pulse)
    );

    `endif
 
 endmodule