`default_nettype none

module tabs_pc (
    input  wire       clk,
    input  wire       rst_n,

    input  wire       advance,
    input  wire       take_branch,
    input  wire [7:0] branch_target,

    output reg  [7:0] pc
);

    always @(posedge clk) begin

        if (!rst_n)
            pc <= 8'b0;

        else if (advance) begin

            if (take_branch)
                pc <= branch_target;

            else
                pc <= pc + 8'd1;

        end
    end

endmodule