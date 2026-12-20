`default_nettype none

module tabs_atu (
    input  wire        clk,
    input  wire        rst_n,

    // Already synchronized GPIO inputs
    input  wire [12:0] gpio_in_sync,

    // CSR interface
    input  wire        csr_we,
    input  wire [7:0]  csr_addr,
    input  wire [15:0] csr_wdata,

    output reg  [15:0] csr_rdata,
    output reg         csr_read_valid,
    output wire        csr_write_valid,

    // Live timestamp
    output wire [31:0] time_now,
    output reg         deadline_pulse
);

    localparam ATU_TIME_LO       = 8'h10;
    localparam ATU_TIME_HI       = 8'h11;
    localparam ATU_SNAPSHOT      = 8'h12;
    localparam ATU_EDGE_CFG      = 8'h13;
    localparam ATU_EDGE_STATUS   = 8'h14;
    localparam ATU_EDGE_SNAPSHOT = 8'h15;
    localparam ATU_INTERVAL_SNAP = 8'h16;
    localparam ATU_DEADLINE_LO    = 8'h17;
    localparam ATU_DEADLINE_HI    = 8'h18;
    localparam ATU_DEADLINE_CMD   = 8'h19;
    localparam ATU_DEADLINE_STATUS = 8'h1A; 
    localparam ATU_PERIOD_STATUS = 8'h1B;
    localparam ATU_PERIOD_SNAP   = 8'h1C;

    // Timebase
    reg [15:0] time_lo;
    reg [15:0] time_hi;
    reg [31:0] snapshot;

    assign time_now = {time_hi, time_lo};

    // Edge capture configuration
    reg [5:0] edge_cfg;

    wire [3:0] pin_select = edge_cfg[3:0];
    wire rise_enable = edge_cfg[4];
    wire fall_enable = edge_cfg[5];

    wire pin_valid = (pin_select < 4'd13);

    wire selected_pin = pin_valid
                      ? gpio_in_sync[pin_select]
                      : 1'b0;

    wire edge_enabled =
        pin_valid && (rise_enable || fall_enable);

    reg previous_pin;
    reg edge_armed;

    wire rising_edge =
        selected_pin && !previous_pin;

    wire falling_edge =
        !selected_pin && previous_pin;

    wire edge_match =
        edge_armed && edge_enabled
        && ((rise_enable && rising_edge)
         || (fall_enable && falling_edge));

    wire config_write =
        csr_we && (csr_addr == ATU_EDGE_CFG);

    // Captured timing information
    reg [31:0] edge_timestamp;
    reg [31:0] interval;

    reg edge_valid;
    reg interval_valid;

    // Pipelined interval subtraction
    reg [16:0] delta_low;
    reg [15:0] delta_high;
    reg delta_pending;

    wire [15:0] corrected_high =
        delta_high - {15'b0, delta_low[16]};

    // Free-running timestamp counter
    always @(posedge clk) begin

        if (!rst_n) begin
            time_lo <= 16'b0;
            time_hi <= 16'b0;
        end else begin

            time_lo <= time_lo + 16'd1;

            if (&time_lo)
                time_hi <= time_hi + 16'd1;

        end
    end

    // Edge detection and interval measurement
    always @(posedge clk) begin

        if (!rst_n) begin

            edge_cfg       <= 6'b0;
            previous_pin   <= 1'b0;
            edge_armed     <= 1'b0;
            edge_timestamp <= 32'b0;
            interval       <= 32'b0;
            edge_valid     <= 1'b0;
            interval_valid <= 1'b0;

            delta_low      <= 17'b0;
            delta_high     <= 16'b0;
            delta_pending  <= 1'b0;

        end else if (config_write) begin

            edge_cfg <= csr_wdata[5:0];

            // Reconfiguration invalidates old measurements.
            // Establish a new baseline before detecting edges.
            edge_armed     <= 1'b0;
            edge_timestamp <= 32'b0;
            interval       <= 32'b0;
            edge_valid     <= 1'b0;
            interval_valid <= 1'b0;
            delta_pending  <= 1'b0;

        end else begin

            previous_pin <= selected_pin;
            edge_armed   <= edge_enabled;

            delta_pending <= 1'b0;

            // Complete the previous interval calculation.
            if (delta_pending) begin

                interval <= {
                    corrected_high,
                    delta_low[15:0]
                };

                interval_valid <= 1'b1;

            end

            // Capture a matching edge.
            if (edge_match) begin

                edge_timestamp <= time_now;

                // Two edges are needed for an interval.
                if (edge_valid) begin

                    delta_low <=
                        {1'b0, time_lo}
                        - {1'b0, edge_timestamp[15:0]};

                    delta_high <=
                        time_hi - edge_timestamp[31:16];

                    delta_pending <= 1'b1;

                end

                edge_valid <= 1'b1;

            end
        end
    end

    // Adaptive period estimator (Q24.8)
    localparam PERIOD_IDLE     = 2'd0;
    localparam PERIOD_FIX_ERR  = 2'd1;
    localparam PERIOD_ADD      = 2'd2;
    localparam PERIOD_FINISH   = 2'd3;

    reg [1:0] period_state;
    reg [31:0] period_estimate;

    reg period_valid;
    reg period_overrun;
    reg period_range_error;

    wire period_busy =
        (period_state != PERIOD_IDLE);

    // Indicates a newly completed interval measurement.
    reg interval_fresh;

    always @(posedge clk) begin

        if (!rst_n || config_write)
            interval_fresh <= 1'b0;
        else
            interval_fresh <= delta_pending;

    end

    // Q24.8 fixed-point conversion.
    wire [31:0] period_sample =
        {interval[23:0], 8'b0};

    wire period_sample_valid =
        (interval[31:24] == 8'b0)
        && (interval[23:0] != 24'b0);

    // Split arithmetic pipeline
    reg [16:0] period_err_lo;
    reg [16:0] period_err_hi;

    reg [16:0] period_sum_lo;
    reg [15:0] period_sum_hi;

    // Signed arithmetic division by four.
    wire [31:0] period_step = {
        period_err_hi[16],
        period_err_hi,
        period_err_lo[15:2]
    };

    always @(posedge clk) begin

        if (!rst_n || config_write) begin

            period_state       <= PERIOD_IDLE;
            period_estimate    <= 32'b0;

            period_valid       <= 1'b0;
            period_overrun     <= 1'b0;
            period_range_error <= 1'b0;

            period_err_lo      <= 17'b0;
            period_err_hi      <= 17'b0;
            period_sum_lo      <= 17'b0;
            period_sum_hi      <= 16'b0;

        end else begin

            if (interval_fresh) begin

                if (!period_sample_valid)
                    period_range_error <= 1'b1;

                else if (period_busy)
                    period_overrun <= 1'b1;

            end

            case (period_state)

                PERIOD_IDLE: begin

                    if (interval_fresh &&
                        period_sample_valid) begin

                        if (!period_valid) begin

                            // Initialize from first measurement.
                            period_estimate <= period_sample;
                            period_valid <= 1'b1;

                        end else begin

                            // Stage 1: Calculate signed error.
                            period_err_lo <=
                                {1'b0, period_sample[15:0]}
                                - {1'b0, period_estimate[15:0]};

                            period_err_hi <=
                                {1'b0, period_sample[31:16]}
                                - {1'b0, period_estimate[31:16]};

                            period_state <= PERIOD_FIX_ERR;

                        end

                    end
                end

                PERIOD_FIX_ERR: begin

                    // Stage 2: Correct subtraction borrow.
                    period_err_hi <= period_err_hi
                        - {16'b0, period_err_lo[16]};

                    period_state <= PERIOD_ADD;

                end

                PERIOD_ADD: begin

                    // Stage 3: Apply one-quarter correction.
                    period_sum_lo <=
                        {1'b0, period_estimate[15:0]}
                        + {1'b0, period_step[15:0]};

                    period_sum_hi <=
                        period_estimate[31:16]
                        + period_step[31:16];

                    period_state <= PERIOD_FINISH;

                end

                PERIOD_FINISH: begin

                    // Stage 4: Complete carry and commit.
                    period_estimate <= {
                        (period_sum_hi
                         + {15'b0, period_sum_lo[16]}),
                        period_sum_lo[15:0]
                    };

                    period_state <= PERIOD_IDLE;

                end

            endcase

        end
    end

    // Shared atomic snapshot register
    always @(posedge clk) begin

        if (!rst_n) begin

            snapshot <= 32'b0;

        end else if (csr_we) begin

            case (csr_addr)

                ATU_SNAPSHOT:
                    snapshot <= time_now;

                ATU_EDGE_SNAPSHOT:
                    snapshot <= edge_valid
                              ? edge_timestamp
                              : 32'b0;

                ATU_INTERVAL_SNAP:
                    snapshot <= interval_valid
                              ? interval
                              : 32'b0;

                ATU_PERIOD_SNAP:
                    snapshot <= period_valid
                                ? period_estimate
                                : 32'b0;

                ATU_PERIOD_STATUS:
                    csr_rdata = {
                    12'b0,
                    period_range_error,
                    period_overrun,
                    period_busy,
                    period_valid
                };

                default: begin
                end

            endcase
        end
    end

        // Hardware deadline scheduler
    reg [31:0] deadline_target;

    reg deadline_armed;
    reg deadline_done;
    reg deadline_rejected;

    wire deadline_hit =
        (time_now == deadline_target);

    // Modular timestamp comparison.
    // Parallel comparisons avoid a full 32-bit subtractor.
    wire deadline_borrow =
        (deadline_target[30:16] < time_now[30:16])
        || ((deadline_target[30:16] == time_now[30:16])
        && (deadline_target[15:0] < time_now[15:0]));

    wire deadline_past =
        deadline_target[31]
        ^ time_now[31]
        ^ deadline_borrow;

    wire deadline_command =
        csr_we && (csr_addr == ATU_DEADLINE_CMD);

    always @(posedge clk) begin

        if (!rst_n) begin

            deadline_target   <= 32'b0;
            deadline_armed    <= 1'b0;
            deadline_done     <= 1'b0;
            deadline_rejected <= 1'b0;
            deadline_pulse    <= 1'b0;

        end else begin

            // Event pulse lasts exactly one cycle.
            deadline_pulse <= 1'b0;

            // Changing the target cancels an existing event.
            if (csr_we && (csr_addr == ATU_DEADLINE_LO)) begin

                deadline_target[15:0] <= csr_wdata;
                deadline_armed    <= 1'b0;
                deadline_done     <= 1'b0;
                deadline_rejected <= 1'b0;

            end else if (csr_we &&
                         (csr_addr == ATU_DEADLINE_HI)) begin

                deadline_target[31:16] <= csr_wdata;
                deadline_armed    <= 1'b0;
                deadline_done     <= 1'b0;
                deadline_rejected <= 1'b0;

            end else if (deadline_command && csr_wdata[1]) begin

                // Cancel takes priority over arm.
                deadline_armed    <= 1'b0;
                deadline_done     <= 1'b0;
                deadline_rejected <= 1'b0;

            end else if (deadline_command && csr_wdata[0]) begin

                deadline_armed    <= 1'b0;
                deadline_done     <= 1'b0;
                deadline_rejected <= 1'b0;

                if (deadline_past) begin

                    deadline_rejected <= 1'b1;

                end else if (deadline_hit) begin

                    deadline_pulse <= 1'b1;
                    deadline_done  <= 1'b1;

                end else begin

                    deadline_armed <= 1'b1;

                end

            end else if (deadline_armed && deadline_hit) begin

                deadline_pulse <= 1'b1;
                deadline_armed <= 1'b0;
                deadline_done  <= 1'b1;

            end

        end
    end

    // CSR read multiplexer
    always @(*) begin

        csr_rdata = 16'b0;
        csr_read_valid = 1'b1;

        case (csr_addr)

            ATU_TIME_LO:
                csr_rdata = snapshot[15:0];

            ATU_TIME_HI:
                csr_rdata = snapshot[31:16];

            ATU_EDGE_CFG:
                csr_rdata = {10'b0, edge_cfg};

            ATU_EDGE_STATUS:
                csr_rdata = {
                    13'b0,
                    edge_armed,
                    interval_valid,
                    edge_valid
                };

            ATU_DEADLINE_LO:
                csr_rdata = deadline_target[15:0];

            ATU_DEADLINE_HI:
                csr_rdata = deadline_target[31:16];

            ATU_DEADLINE_STATUS:
                csr_rdata = {
                    13'b0,
                    deadline_rejected,
                    deadline_done,
                    deadline_armed
                };
            default:
                csr_read_valid = 1'b0;

        endcase
    end

    // CSR write validation
    assign csr_write_valid =
            (csr_addr == ATU_SNAPSHOT)
        || (csr_addr == ATU_EDGE_CFG)
        || (csr_addr == ATU_EDGE_SNAPSHOT)
        || (csr_addr == ATU_INTERVAL_SNAP)
        || (csr_addr == ATU_DEADLINE_LO)
        || (csr_addr == ATU_DEADLINE_HI)
        || (csr_addr == ATU_DEADLINE_CMD)
        || (csr_addr == ATU_PERIOD_SNAP);

    wire _unused = &{csr_wdata[15:6], 1'b0};

endmodule