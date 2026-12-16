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
  tt_um_example user_project (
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

`endif

endmodule
