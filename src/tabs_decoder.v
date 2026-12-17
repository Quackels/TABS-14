`default_nettype none

module tabs_decoder (
    input  wire [31:0] instr,

    // Decoded operand fields
    output wire [2:0]  rd,
    output wire [2:0]  ra,
    output wire [2:0]  rb,
    output wire [15:0] imm16,

    // ALU and writeback controls
    output reg  [3:0]  alu_op,
    output reg         use_imm,
    output wire        reg_we,
    output wire        flags_we,

    // Branch controls
    output wire        branch_en,
    output wire [3:0]  branch_cond,
    output wire [7:0]  branch_target,

    // Special register controls
    output wire        csr_read_en,
    output wire        csr_write_en,
    output wire [7:0]  csr_addr,

    // Timing controls
    output wire        wait_imm_en,
    output wire        wait_reg_en,
    output wire [25:0] wait_count,

    // Execution controls
    output wire        halt,
    output wire        illegal
);

    wire [5:0] opcode;

    assign opcode = instr[31:26];

    // Extract instruction fields
    assign rd = instr[25:23];
    assign ra = instr[22:20];
    assign rb = instr[19:17];

    assign imm16 = instr[15:0];

    assign branch_cond   = instr[25:22];
    assign branch_target = instr[7:0];

    assign csr_addr   = instr[7:0];
    assign wait_count = instr[25:0];

    // Internal instruction categories
    localparam [3:0]
        K_ILLEGAL   = 4'd0,
        K_NOP       = 4'd1,
        K_HALT      = 4'd2,
        K_ALU       = 4'd3,
        K_CMP       = 4'd4,
        K_BRANCH    = 4'd5,
        K_CSR_READ  = 4'd6,
        K_CSR_WRITE = 4'd7,
        K_WAIT_IMM  = 4'd8,
        K_WAIT_REG  = 4'd9;

    reg [3:0] kind;

    // Generate control signals
    assign reg_we = (kind == K_ALU)
                 || (kind == K_CSR_READ);

    assign flags_we = (kind == K_ALU)
                   || (kind == K_CMP);

    assign branch_en    = (kind == K_BRANCH);
    assign csr_read_en  = (kind == K_CSR_READ);
    assign csr_write_en = (kind == K_CSR_WRITE);
    assign wait_imm_en  = (kind == K_WAIT_IMM);
    assign wait_reg_en  = (kind == K_WAIT_REG);

    assign halt    = (kind == K_HALT);
    assign illegal = (kind == K_ILLEGAL);

    // Main instruction decoder
    always @(*) begin

        // Safe defaults
        kind    = K_ILLEGAL;
        alu_op  = 4'h0;
        use_imm = 1'b0;

        case (opcode)

            // NOP
            6'h00: begin
                if (instr[25:0] == 26'b0)
                    kind = K_NOP;
            end

            // HALT
            6'h01: begin
                if (instr[25:0] == 26'b0)
                    kind = K_HALT;
            end

            // Conditional branch
            6'h02: begin
                if ((instr[21:8] == 14'b0)
                    && (branch_cond != 4'hF))
                    kind = K_BRANCH;
            end

            // Read special register
            6'h03: begin
                if (instr[22:8] == 15'b0)
                    kind = K_CSR_READ;
            end

            // Write special register
            6'h04: begin
                if ((rd == 3'b0)
                    && (instr[19:8] == 12'b0))
                    kind = K_CSR_WRITE;
            end

            // Binary register operations
            // ADD, SUB, AND, OR, XOR
            6'h10, 6'h11, 6'h12,
            6'h13, 6'h14: begin

                if (instr[16:0] == 17'b0) begin
                    kind   = K_ALU;
                    alu_op = opcode[3:0];
                end
            end

            // Unary operations
            // NOT, SHL, SHR
            6'h15, 6'h16, 6'h17: begin

                if (instr[19:0] == 20'b0) begin
                    kind   = K_ALU;
                    alu_op = opcode[3:0];
                end
            end

            // MOV Rd, Rb
            6'h18: begin
                if ((ra == 3'b0)
                    && (instr[16:0] == 17'b0)) begin

                    kind   = K_ALU;
                    alu_op = 4'h8;
                end
            end

            // CMP Ra, Rb
            6'h19: begin
                if ((rd == 3'b0)
                    && (instr[16:0] == 17'b0)) begin

                    kind   = K_CMP;
                    alu_op = 4'h1;
                end
            end

            // Binary immediate operations
            // ADDI, SUBI, ANDI, ORI, XORI
            6'h20, 6'h21, 6'h22,
            6'h23, 6'h24: begin

                if (instr[19:16] == 4'b0) begin
                    kind    = K_ALU;
                    alu_op  = opcode[3:0];
                    use_imm = 1'b1;
                end
            end

            // MOVI Rd, Imm16
            6'h28: begin
                if (instr[22:16] == 7'b0) begin

                    kind    = K_ALU;
                    alu_op  = 4'h8;
                    use_imm = 1'b1;
                end
            end

            // CMPI Ra, Imm16
            6'h29: begin
                if ((rd == 3'b0)
                    && (instr[19:16] == 4'b0)) begin

                    kind    = K_CMP;
                    alu_op  = 4'h1;
                    use_imm = 1'b1;
                end
            end

            // WAIT immediate
            6'h30: begin
                kind = K_WAIT_IMM;
            end

            // WAIT register
            6'h31: begin
                if ((rd == 3'b0)
                    && (instr[19:0] == 20'b0))
                    kind = K_WAIT_REG;
            end

            // Unallocated opcode
            default: begin
                kind = K_ILLEGAL;
            end

        endcase
    end

endmodule