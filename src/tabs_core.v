`default_nettype none

module tabs_core (
    input  wire        clk,
    input  wire        rst_n,

    // Execution control
    input  wire        start,
    input  wire        instr_valid,

    // Instruction interface
    input  wire [31:0] instr,
    output wire [7:0]  pc,

    // Processor status
    output reg         halted,
    output reg         fault,
    output wire [3:0]  flags,
    output wire        retire,

    // Peripheral CSR interface
    output wire [7:0]  csr_addr,
    output wire [15:0] csr_wdata,
    output wire        csr_we,

    input  wire [15:0] csr_rdata,
    input  wire        csr_read_valid,
    input  wire        csr_write_valid
);

    // Decoder outputs
    wire [2:0] rd;
    wire [2:0] ra;
    wire [2:0] rb;

    wire [15:0] imm16;

    wire [3:0] alu_op;
    wire use_imm;
    wire reg_we;
    wire flags_we;

    wire branch_en;
    wire [3:0] branch_cond;
    wire [7:0] branch_target;

    wire csr_read_en;
    wire csr_write_en;
    wire wait_imm_en;
    wire wait_reg_en;
    wire [25:0] wait_count;

    wire dec_halt;
    wire illegal;

    // Datapath signals
    wire [15:0] reg_a;
    wire [15:0] reg_b;
    wire [15:0] operand_b;
    wire [15:0] alu_result;

    wire [3:0] alu_flags;

    // Control flow
    wire take_branch;
    wire unsupported;
    wire bad_instruction;

    // Invalid CSR accesses generate a processor fault.
    assign unsupported =
           (csr_read_en && !csr_read_valid)
        || (csr_write_en && !csr_write_valid);

    // Deterministic instruction timing.
    reg [15:0] wait_remaining_lo;
    reg [9:0] wait_remaining_hi;

    wire wait_active =
        (wait_remaining_lo != 16'b0)
        || (wait_remaining_hi != 10'b0);

    wire [25:0] wait_value =
        wait_imm_en ? wait_count : {10'b0, reg_a};

    always @(posedge clk) begin

        if (!rst_n) begin

            wait_remaining_lo <= 16'b0;
            wait_remaining_hi <= 10'b0;

        end else if (wait_active) begin

            wait_remaining_lo <=
                wait_remaining_lo - 16'd1;

            if (wait_remaining_lo == 16'b0)
                wait_remaining_hi <=
                    wait_remaining_hi - 10'd1;

        end else if (retire &&
                     (wait_imm_en || wait_reg_en)) begin

            wait_remaining_lo <= wait_value[15:0];
            wait_remaining_hi <= wait_value[25:16];

        end
    end

    assign bad_instruction = illegal
                           || unsupported;

    // An instruction retires only when
    // the processor is allowed to execute.
    assign retire = rst_n
                 && !halted
                 && instr_valid
                 && !bad_instruction
                 && !wait_active;
    
    assign csr_we = retire && csr_write_en;
    assign csr_wdata = reg_a;

    // Operand multiplexer
    assign operand_b = use_imm
                     ? imm16
                     : reg_b;

    // Instruction decoder
    tabs_decoder decoder (
        .instr(instr),

        .rd(rd),
        .ra(ra),
        .rb(rb),
        .imm16(imm16),

        .alu_op(alu_op),
        .use_imm(use_imm),
        .reg_we(reg_we),
        .flags_we(flags_we),

        .branch_en(branch_en),
        .branch_cond(branch_cond),
        .branch_target(branch_target),

        .csr_read_en(csr_read_en),
        .csr_write_en(csr_write_en),
        .csr_addr(csr_addr),

        .wait_imm_en(wait_imm_en),
        .wait_reg_en(wait_reg_en),
        .wait_count(wait_count),

        .halt(dec_halt),
        .illegal(illegal)
    );

    // General-purpose register file
    tabs_regfile register_file (
        .clk(clk),
        .rst_n(rst_n),

        .we(retire && reg_we),
        .wr_addr(rd),
        .wr_data(csr_read_en ? csr_rdata : alu_result),

        .rd_addr_a(ra),
        .rd_data_a(reg_a),

        .rd_addr_b(rb),
        .rd_data_b(reg_b)
    );

    // Arithmetic logic unit
    tabs_alu alu (
        .a(reg_a),
        .b(operand_b),
        .op(alu_op),

        .result(alu_result),
        .zero(alu_flags[3]),
        .negative(alu_flags[2]),
        .carry(alu_flags[1]),
        .overflow(alu_flags[0])
    );

    // Status register
    tabs_status status (
        .clk(clk),
        .rst_n(rst_n),

        .we(retire && flags_we),

        .flags_in(alu_flags),
        .flags_out(flags)
    );

    // Branch evaluation
    tabs_branch branch_controller (
        .branch_en(branch_en),
        .branch_cond(branch_cond),

        .zero(flags[3]),
        .negative(flags[2]),
        .carry(flags[1]),
        .overflow(flags[0]),

        .take_branch(take_branch)
    );

    // Program counter
    tabs_pc program_counter (
        .clk(clk),
        .rst_n(rst_n),

        .advance(retire),
        .take_branch(take_branch),
        .branch_target(branch_target),

        .pc(pc)
    );

    // Execution state
    always @(posedge clk) begin

        if (!rst_n) begin
            halted <= 1'b1;
            fault  <= 1'b0;
        end

        else if (halted) begin

            if (start && !fault)
                halted <= 1'b0;

        end

        else if (instr_valid && !wait_active) begin

            if (bad_instruction) begin
                halted <= 1'b1;
                fault  <= 1'b1;
            end

            else if (dec_halt) begin
                halted <= 1'b1;
            end

        end
    end

endmodule