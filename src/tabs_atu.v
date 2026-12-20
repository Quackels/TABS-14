`default_nettype none

module tabs_atu (
    input  wire        clk,
    input  wire        rst_n,

    // Peripheral CSR interface
    input  wire        csr_we,
    input  wire [7:0]  csr_addr,
    input  wire [15:0] csr_wdata,

    output reg  [15:0] csr_rdata,
    output reg         csr_read_valid,
    output wire        csr_write_valid,

    // Live timestamp
    output wire [31:0] time_now
);

    localparam ATU_TIME_LO  = 8'h10;
    localparam ATU_TIME_HI  = 8'h11;
    localparam ATU_SNAPSHOT = 8'h12;

    // Split counter to limit increment logic depth.
    reg [15:0] time_lo;
    reg [15:0] time_hi;

    // Atomic timestamp snapshot
    reg [31:0] snapshot;

    assign time_now = {time_hi, time_lo};

    always @(posedge clk) begin

        if (!rst_n) begin

            time_lo  <= 16'b0;
            time_hi  <= 16'b0;
            snapshot <= 32'b0;

        end else begin

            // Advance time every clock cycle.
            time_lo <= time_lo + 16'd1;

            // Carry into upper counter.
            if (&time_lo)
                time_hi <= time_hi + 16'd1;

            // Capture timestamp before increment.
            if (csr_we && csr_write_valid)
                snapshot <= time_now;

        end
    end

    // CSR read interface
    always @(*) begin

        csr_rdata = 16'b0;
        csr_read_valid = 1'b1;

        case (csr_addr)

            ATU_TIME_LO:
                csr_rdata = snapshot[15:0];

            ATU_TIME_HI:
                csr_rdata = snapshot[31:16];

            default:
                csr_read_valid = 1'b0;

        endcase
    end

    // Only the snapshot command is writable.
    assign csr_write_valid =
        (csr_addr == ATU_SNAPSHOT);

    // Reserved for future ATU registers.
    wire _unused = &{csr_wdata, 1'b0};

endmodule