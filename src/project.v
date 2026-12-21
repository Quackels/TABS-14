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

    // Host interface.
    wire host_mode = ui_in[7];
    wire host_load = ui_in[5];
    wire host_start = ui_in[6];

    reg [2:0] byte_count;
    reg [7:0] program_addr;
    reg [23:0] program_upper;

    wire [7:0] pc;
    wire [3:0] flags;

    wire halted;
    wire fault;
    wire retire;
    wire prog_ready;

    wire [6:0] gpio_dout;
    wire [7:0] gpio_bout;
    wire [7:0] gpio_boe;

    wire deadline_pulse;
    wire fractional_pulse;

    wire load_accept =
        ena && rst_n && host_mode
        && host_load && halted && !fault;

    wire program_write =
        load_accept && (byte_count == 3'd4);

    wire cpu_start =
        ena && !host_mode && host_start
        && (byte_count == 3'd0);

    // Programming frame:
    // Address, Byte 3, Byte 2, Byte 1, Byte 0

    always @(posedge clk) begin

        if (!rst_n || !host_mode) begin

            byte_count <= 3'b0;
            program_addr <= 8'b0;
            program_upper <= 24'b0;

        end else if (load_accept) begin

            case (byte_count)

                3'd0: begin
                    program_addr <= uio_in;
                    byte_count <= 3'd1;
                end

                3'd1: begin
                    program_upper[23:16] <= uio_in;
                    byte_count <= 3'd2;
                end

                3'd2: begin
                    program_upper[15:8] <= uio_in;
                    byte_count <= 3'd3;
                end

                3'd3: begin
                    program_upper[7:0] <= uio_in;
                    byte_count <= 3'd4;
                end

                3'd4: begin
                    byte_count <= 3'd0;
                end

                default:
                    byte_count <= 3'd0;

            endcase

        end
    end

    tabs_system #(
        .IMEM_DEPTH(IMEM_DEPTH)
    ) processor (
        .clk(clk),
        .rst_n(rst_n),

        .prog_we(program_write),
        .prog_addr(program_addr),
        .prog_data({program_upper, uio_in}),
        .prog_ready(prog_ready),

        .start(cpu_start),

        .pc(pc),
        .flags(flags),
        .halted(halted),
        .fault(fault),
        .retire(retire),

        .dedicated_in(ui_in[4:0]),
        .bidir_in(host_mode ? 8'b0 : uio_in),

        .dedicated_out(gpio_dout),
        .bidir_out(gpio_bout),
        .bidir_oe(gpio_boe),

        .deadline_pulse(deadline_pulse),
        .fractional_pulse(fractional_pulse)
    );

    // In host mode, select between PC and status.
    wire [7:0] host_status = {
        fault,
        halted,
        flags,
        prog_ready,
        (byte_count == 3'd0)
    };

    wire [7:0] host_output =
        host_start ? pc : host_status;

    wire [7:0] runtime_output = {
        deadline_pulse | fractional_pulse,
        gpio_dout
    };

    assign uo_out =
        (ena && rst_n)
        ? (host_mode ? host_output : runtime_output)
        : 8'b0;

    // All bidirectional pins become inputs in host mode.
    assign uio_oe =
        (ena && rst_n && !host_mode)
        ? gpio_boe : 8'b0;

    assign uio_out =
        (ena && rst_n && !host_mode)
        ? gpio_bout : 8'b0;

    wire _unused = &{retire, 1'b0};

endmodule