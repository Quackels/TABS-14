`default_nettype none

module tabs_branch (
    input  wire       branch_en,
    input  wire [3:0] branch_cond,

    input  wire       zero,
    input  wire       negative,
    input  wire       carry,
    input  wire       overflow,

    output reg        take_branch
);

    always @(*) begin

        take_branch = 1'b0;

        if (branch_en) begin

            case (branch_cond)

                4'h0: take_branch = 1'b1;

                4'h1: take_branch = zero;
                4'h2: take_branch = !zero;

                4'h3: take_branch = carry;
                4'h4: take_branch = !carry;

                4'h5: take_branch = negative;
                4'h6: take_branch = !negative;

                4'h7: take_branch = overflow;
                4'h8: take_branch = !overflow;

                // Unsigned comparisons
                4'h9: take_branch = carry && !zero;
                4'hA: take_branch = !carry || zero;

                // Signed comparisons
                4'hB: take_branch =
                    (negative == overflow);

                4'hC: take_branch =
                    (negative != overflow);

                4'hD: take_branch =
                    !zero && (negative == overflow);

                4'hE: take_branch =
                    zero || (negative != overflow);

                // Reserved condition
                default: take_branch = 1'b0;

            endcase
        end
    end

endmodule