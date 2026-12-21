import cocotb
from cocotb.triggers import Timer


@cocotb.test()
async def test_core(dut):

    if not hasattr(dut, "core_pc"):
        dut._log.info("Core test is RTL-only")
        return

    # Instruction encoding helpers

    def reg(op, rd, ra, rb):
        return (
            (op << 26)
            | (rd << 23)
            | (ra << 20)
            | (rb << 17)
        )

    def imm(op, rd, ra, value):
        return (
            (op << 26)
            | (rd << 23)
            | (ra << 20)
            | (value & 0xFFFF)
        )

    def branch(cond, target):
        return (
            (0x02 << 26)
            | (cond << 22)
            | target
        )

    async def tick():
        dut.clk.value = 0
        await Timer(10, unit="ns")

        dut.clk.value = 1
        await Timer(10, unit="ns")

        dut.clk.value = 0
        await Timer(10, unit="ns")

    async def reset():

        dut.core_start.value = 0
        dut.core_instr_valid.value = 0
        dut.core_instr.value = 0

        dut.rst_n.value = 0
        await tick()

        dut.rst_n.value = 1

        assert int(dut.core_pc.value) == 0
        assert int(dut.core_flags.value) == 0
        assert int(dut.core_halted.value) == 1
        assert int(dut.core_fault.value) == 0

    async def start():

        dut.core_instr_valid.value = 0
        dut.core_start.value = 1

        await tick()

        dut.core_start.value = 0

        assert int(dut.core_halted.value) == 0

    async def step(word, next_pc, flags,
                   halted=0, fault=0):

        dut.core_instr.value = word
        dut.core_instr_valid.value = 1

        await tick()

        assert int(dut.core_pc.value) == next_pc
        assert int(dut.core_flags.value) == flags
        assert int(dut.core_halted.value) == halted
        assert int(dut.core_fault.value) == fault

    async def peek_register(address):

        # Read the register through operand A.
        # No instruction executes during this read.
        dut.core_instr_valid.value = 0

        dut.core_instr.value = reg(
            0x19, 0, address, 0
        )

        await Timer(1, unit="ns")

        return int(dut.unit_core.reg_a.value)

    # TEST 1: Reset and startup

    await reset()

    for i in range(8):
        assert await peek_register(i) == 0

    # Instruction must not execute while halted.
    dut.core_instr.value = imm(
        0x28, 1, 0, 123
    )

    dut.core_instr_valid.value = 1

    await tick()

    assert int(dut.core_pc.value) == 0
    assert await peek_register(1) == 0

    await start()

    dut._log.info("PASS: Reset and startup")

    # TEST 2: Instruction-valid stall

    dut.core_instr.value = imm(
        0x28, 3, 0, 0xFFFF
    )

    dut.core_instr_valid.value = 0

    await tick()

    assert int(dut.core_pc.value) == 0
    assert int(dut.core_flags.value) == 0
    assert await peek_register(3) == 0

    dut._log.info("PASS: Instruction stall")

    # TEST 3: Execute a complete program
    # Python models instruction memory.

    program = {
        0: imm(0x28, 0, 0, 0xBEEF),
        1: imm(0x28, 1, 0, 5),
        2: imm(0x28, 2, 0, 7),
        3: reg(0x10, 3, 1, 2),
        4: imm(0x29, 0, 3, 12),
        5: branch(1, 7),
        6: 0xFC000000,
        7: imm(0x21, 3, 3, 2),
        8: imm(0x29, 0, 3, 10),
        9: branch(2, 0xFF),
        10: 0x00000000,
        11: 0x04000000,
    }

    # Current PC, next PC, expected flags
    trace = [
        (0, 1, 0x4),
        (1, 2, 0x0),
        (2, 3, 0x0),
        (3, 4, 0x0),
        (4, 5, 0xA),
        (5, 7, 0xA),
        (7, 8, 0x2),
        (8, 9, 0xA),
        (9, 10, 0xA),
        (10, 11, 0xA),
        (11, 12, 0xA),
    ]

    for address, next_pc, flags in trace:

        assert int(dut.core_pc.value) == address

        await step(
            program[address],
            next_pc,
            flags,
            halted=int(address == 11)
        )

    assert await peek_register(0) == 0xBEEF
    assert await peek_register(1) == 5
    assert await peek_register(2) == 7
    assert await peek_register(3) == 10

    dut._log.info("PASS: Complete machine-code program")

    # TEST 4: HALT and resume

    await step(
        imm(0x28, 4, 0, 0x1234),
        12,
        0xA,
        halted=1
    )

    assert await peek_register(4) == 0

    await start()

    await step(
        imm(0x28, 4, 0, 0x1234),
        13,
        0
    )

    await step(
        0x04000000,
        14,
        0,
        halted=1
    )

    assert await peek_register(4) == 0x1234

    dut._log.info("PASS: HALT and resume")

    # TEST 5: Illegal instruction fault

    await start()

    await step(
        0xFC000000,
        14,
        0,
        halted=1,
        fault=1
    )

    # Start cannot clear a fault.
    dut.core_start.value = 1
    await tick()
    dut.core_start.value = 0

    assert int(dut.core_halted.value) == 1
    assert int(dut.core_fault.value) == 1
    assert int(dut.core_pc.value) == 14

    dut._log.info("PASS: Illegal instruction fault")

    # TEST 6: Reset clears processor state

    await reset()

    for i in range(8):
        assert await peek_register(i) == 0

    dut._log.info("PASS: Reset recovery")

    # TEST 7: Deterministic timing hardware

    await start()

    # Initialize R1 to three.
    await step(
        imm(0x28, 1, 0, 3),
        1,
        0
    )

    await step(
        imm(0x29, 0, 1, 3),
        2,
        0xA
    )

    # WAIT 0 behaves like NOP.
    await step(
        (0x30 << 26),
        3,
        0xA
    )

    # WAIT 5 retires and inserts five idle cycles.
    await step(
        (0x30 << 26) | 5,
        4,
        0xA
    )

    # Present HALT while the CPU is waiting.
    # It must not execute during the countdown.
    dut.core_instr.value = 0x04000000
    dut.core_instr_valid.value = 1

    for _ in range(5):

        await Timer(1, unit="ns")

        assert int(dut.core_retire.value) == 0

        await tick()

        assert int(dut.core_pc.value) == 4
        assert int(dut.core_halted.value) == 0
        assert int(dut.core_fault.value) == 0
        assert int(dut.core_flags.value) == 0xA

    await step(
        0x00000000,
        5,
        0xA
    )

    dut._log.info("PASS: Immediate wait timing")

    # WAITR R1: three idle cycles.
    await step(
        (0x31 << 26) | (1 << 20),
        6,
        0xA
    )

    dut.core_instr.value = 0x00000000

    for _ in range(3):

        await Timer(1, unit="ns")

        assert int(dut.core_retire.value) == 0

        await tick()

        assert int(dut.core_pc.value) == 6

    await step(
        0x00000000,
        7,
        0xA
    )

    dut._log.info("PASS: Register wait timing")

    # TEST 8: Countdown borrow across 16-bit boundary.

    await step(
        (0x30 << 26) | 65537,
        8,
        0xA
    )

    await tick()
    await tick()

    assert int(
        dut.unit_core.wait_remaining_hi.value
    ) == 0

    assert int(
        dut.unit_core.wait_remaining_lo.value
    ) == 65535

    assert int(dut.core_pc.value) == 8

    dut._log.info("PASS: Split countdown arithmetic")

    # TEST 9: Reset cancels an active wait.

    await reset()
    await start()

    await step(
        0x00000000,
        1,
        0
    )

    dut._log.info("PASS: Wait reset recovery")

    await reset()

    dut._log.info("ALL TABS-14 CPU CORE TESTS PASSED")