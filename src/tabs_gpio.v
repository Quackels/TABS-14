`default_nettype none

module tabs_gpio (
    input  wire        clk,
    input  wire        rst_n,

    // External protocol pins
    input  wire [4:0]  dedicated_in,
    input  wire [7:0]  bidir_in,

    output wire [6:0]  dedicated_out,
    output wire [7:0]  bidir_out,
    output wire [7:0]  bidir_oe,
    output wire [12:0] input_synced,

    // CSR interface
    input  wire        csr_we,
    input  wire [7:0]  csr_addr,
    input  wire [15:0] csr_wdata,

    output reg  [15:0] csr_rdata,
    output reg         csr_read_valid,
    output reg         csr_write_valid
);

    localparam GPIO_IN     = 8'h00;
    localparam GPIO_OUT    = 8'h01;
    localparam GPIO_OE     = 8'h02;
    localparam GPIO_SET    = 8'h03;
    localparam GPIO_CLR    = 8'h04;
    localparam GPIO_XOR    = 8'h05;
    localparam GPIO_OE_SET = 8'h06;
    localparam GPIO_OE_CLR = 8'h07;

    // GPIO storage
    reg [14:0] gpio_out;
    reg [7:0]  gpio_oe;

    // Two-stage input synchronizer
    reg [12:0] input_meta;
    reg [12:0] input_sync;

    assign input_synced = input_sync;

    always @(posedge clk) begin

        if (!rst_n) begin

            input_meta <= 13'b0;
            input_sync <= 13'b0;

        end else begin

            input_meta <= {
                bidir_in,
                dedicated_in
            };

            input_sync <= input_meta;

        end
    end

    // GPIO register writes
    always @(posedge clk) begin

        if (!rst_n) begin

            gpio_out <= 15'b0;
            gpio_oe  <= 8'b0;

        end else if (csr_we) begin

            case (csr_addr)

                GPIO_OUT:
                    gpio_out <= csr_wdata[14:0];

                GPIO_OE:
                    gpio_oe <= csr_wdata[7:0];

                GPIO_SET:
                    gpio_out <= gpio_out
                              | csr_wdata[14:0];

                GPIO_CLR:
                    gpio_out <= gpio_out
                              & ~csr_wdata[14:0];

                GPIO_XOR:
                    gpio_out <= gpio_out
                              ^ csr_wdata[14:0];

                GPIO_OE_SET:
                    gpio_oe <= gpio_oe
                             | csr_wdata[7:0];

                GPIO_OE_CLR:
                    gpio_oe <= gpio_oe
                             & ~csr_wdata[7:0];

                default: begin
                end

            endcase
        end
    end

    // CSR read multiplexer
    always @(*) begin

        csr_rdata = 16'b0;
        csr_read_valid = 1'b1;

        case (csr_addr)

            GPIO_IN:
                csr_rdata = {3'b0, input_sync};

            GPIO_OUT:
                csr_rdata = {1'b0, gpio_out};

            GPIO_OE:
                csr_rdata = {8'b0, gpio_oe};

            default:
                csr_read_valid = 1'b0;

        endcase
    end

    // CSR write-address validation
    always @(*) begin

        case (csr_addr)

            GPIO_OUT,
            GPIO_OE,
            GPIO_SET,
            GPIO_CLR,
            GPIO_XOR,
            GPIO_OE_SET,
            GPIO_OE_CLR:
                csr_write_valid = 1'b1;

            default:
                csr_write_valid = 1'b0;

        endcase
    end

    // Physical output mapping
    assign dedicated_out = gpio_out[6:0];
    assign bidir_out     = gpio_out[14:7];
    assign bidir_oe      = gpio_oe;

    wire _unused = &{csr_wdata[15], 1'b0};

endmodule