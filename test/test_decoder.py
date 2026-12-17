import random
import cocotb

from cocotb.triggers import Timer


@cocotb.test()
async def test_tabs_decoder(dut):

    if not hasattr(dut, "dec_instr"):
        dut._log.info("Decoder test is RTL-only")
        return

    rng = random.Random(14)

    # Instruction field masks
    RD = 0x7 << 23
    RA = 0x7 << 20
    RB = 0x7 << 17
    IMM = 0xFFFF
    COND = 0xF << 22
    ADDR = 0xFF

    PAYLOAD = (1 << 26) - 1

    vectors_tested = 0

    controls = {
        "alu_op": 0,
        "use_imm": 0,
        "reg_we": 0,
        "flags_we": 0,
        "branch_en": 0,
        "csr_read_en": 0,
        "csr_write_en": 0,
        "wait_imm_en": 0,
        "wait_reg_en": 0,
        "halt": 0,
        "illegal": 0,
    }

    async def check(word, expected=None):

        nonlocal vectors_tested

        dut.dec_instr.value = word
        await Timer(1, unit="ns")

        result = controls.copy()

        if expected is None:
            result["illegal"] = 1
        else:
            result.update(expected)

        # Verify every control signal
        for name, value in result.items():

            actual = int(
                getattr(dut, "dec_" + name).value
            )

            assert actual == value, (
                f"Instruction {word:08X}: "
                f"{name} expected {value}, "
                f"got {actual}"
            )

        # Verify operand extraction
        assert int(dut.dec_rd.value) == (
            (word >> 23) & 7
        )

        assert int(dut.dec_ra.value) == (
            (word >> 20) & 7
        )

        assert int(dut.dec_rb.value) == (
            (word >> 17) & 7
        )

        assert int(dut.dec_imm16.value) == (
            word & 0xFFFF
        )

        assert int(dut.dec_branch_cond.value) == (
            (word >> 22) & 0xF
        )

        assert int(dut.dec_branch_target.value) == (
            word & 0xFF
        )

        assert int(dut.dec_csr_addr.value) == (
            word & 0xFF
        )

        assert int(dut.dec_wait_count.value) == (
            word & PAYLOAD
        )

        vectors_tested += 1

    # Opcode, allowed payload bits, expected controls
    specs = {
        0x00: (0, {}),
        0x01: (0, {"halt": 1}),
        0x02: (COND | ADDR, {"branch_en": 1}),

        0x03: (
            RD | ADDR,
            {"csr_read_en": 1, "reg_we": 1}
        ),

        0x04: (
            RA | ADDR,
            {"csr_write_en": 1}
        ),

        0x18: (
            RD | RB,
            {"alu_op": 8, "reg_we": 1,
             "flags_we": 1}
        ),

        0x19: (
            RA | RB,
            {"alu_op": 1, "flags_we": 1}
        ),

        0x28: (
            RD | IMM,
            {"alu_op": 8, "use_imm": 1,
             "reg_we": 1, "flags_we": 1}
        ),

        0x29: (
            RA | IMM,
            {"alu_op": 1, "use_imm": 1,
             "flags_we": 1}
        ),

        0x30: (
            PAYLOAD,
            {"wait_imm_en": 1}
        ),

        0x31: (
            RA,
            {"wait_reg_en": 1}
        ),
    }

    # Binary register operations
    for op in range(0x10, 0x15):
        specs[op] = (
            RD | RA | RB,
            {"alu_op": op & 0xF,
             "reg_we": 1, "flags_we": 1}
        )

    # Unary operations
    for op in range(0x15, 0x18):
        specs[op] = (
            RD | RA,
            {"alu_op": op & 0xF,
             "reg_we": 1, "flags_we": 1}
        )

    # Binary immediate operations
    for op in range(0x20, 0x25):
        specs[op] = (
            RD | RA | IMM,
            {"alu_op": op & 0xF,
             "use_imm": 1, "reg_we": 1,
             "flags_we": 1}
        )

    # TEST 1: All 64 opcode values
    for op in range(64):

        base = op << 26

        if op in specs:
            _, expected = specs[op]
            await check(base, expected)
        else:
            await check(base)

    dut._log.info("PASS: All 64 opcode values")

    # TEST 2: Random valid operands
    for op, (allowed, expected) in specs.items():

        for _ in range(32):

            payload = rng.getrandbits(26) & allowed

            # Condition 0xF is reserved
            if op == 0x02:
                payload = (
                    (payload & ~COND)
                    | (rng.randrange(15) << 22)
                )

            await check(
                (op << 26) | payload,
                expected
            )

    dut._log.info("PASS: Random valid instructions")

    # TEST 3: Reserved bits
    for op, (allowed, _) in specs.items():

        for bit in range(26):

            if not (allowed & (1 << bit)):
                await check(
                    (op << 26) | (1 << bit)
                )

    dut._log.info("PASS: Reserved bit validation")

    # TEST 4: All branch condition codes
    for cond in range(16):

        word = (
            (0x02 << 26)
            | (cond << 22)
            | 0xFF
        )

        if cond == 0xF:
            await check(word)
        else:
            await check(word, {"branch_en": 1})

    dut._log.info("PASS: Branch condition decoding")

    # TEST 5: Known program instructions
    await check(
        0xA0800005,
        specs[0x28][1]
    )

    await check(
        0xA1000007,
        specs[0x28][1]
    )

    await check(
        0x41940000,
        specs[0x10][1]
    )

    await check(
        0x04000000,
        specs[0x01][1]
    )

    dut._log.info(
        f"ALL DECODER TESTS PASSED: "
        f"{vectors_tested} instruction vectors"
    )