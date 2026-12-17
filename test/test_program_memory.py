import cocotb
from cocotb.triggers import Timer


@cocotb.test()
async def test_program_memory(dut):

    if not hasattr(dut, "sys64_pc"):
        dut._log.info("Program memory test is RTL-only")
        return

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

    def state(size):

        prefix = f"sys{size}_"

        return (
            int(getattr(dut, prefix + "pc").value),
            int(getattr(dut, prefix + "halted").value),
            int(getattr(dut, prefix + "fault").value),
        )

    def check_both(pc, halted=0, fault=0):

        expected = (pc, halted, fault)

        for size in (64, 256):
            assert state(size) == expected, (
                f"DEPTH={size}: "
                f"expected {expected}, "
                f"got {state(size)}"
            )

    def ready():

        return (
            int(dut.sys64_ready.value),
            int(dut.sys256_ready.value),
        )

    async def reset():

        dut.sys_start.value = 0
        dut.sys_prog_we.value = 0
        dut.sys_prog_addr.value = 0
        dut.sys_prog_data.value = 0

        dut.rst_n.value = 0

        await tick()

        dut.rst_n.value = 1

        await Timer(1, unit="ns")

        check_both(0, halted=1)

        assert ready() == (1, 1)

    async def load(address, word,
                   expected=(1, 1),
                   simultaneous_start=False):

        dut.sys_prog_addr.value = address
        dut.sys_prog_data.value = word
        dut.sys_prog_we.value = 1
        dut.sys_start.value = int(
            simultaneous_start
        )

        await Timer(1, unit="ns")

        assert ready() == expected

        await tick()

        dut.sys_prog_we.value = 0
        dut.sys_start.value = 0

    async def start():

        dut.sys_prog_we.value = 0
        dut.sys_start.value = 1

        await tick()

        dut.sys_start.value = 0

        check_both(0)

    # TEST 1: Program loading and overwrite

    await reset()

    # Attempt to write and start simultaneously.
    # Programming must take priority.

    await load(
        2,
        0xFC000000,
        simultaneous_start=True
    )

    check_both(0, halted=1)

    # Upload a complete program.

    program = {
        0: imm(0x28, 1, 0, 3),
        1: imm(0x28, 2, 0, 0),

        2: imm(0x20, 2, 2, 1),
        3: imm(0x21, 1, 1, 1),
        4: imm(0x29, 0, 1, 0),

        5: branch(2, 2),

        6: imm(0x29, 0, 2, 3),
        7: branch(1, 9),

        8: 0xFC000000,
        9: 0x04000000,
    }

    for address, word in program.items():
        await load(address, word)

    check_both(0, halted=1)

    dut._log.info("PASS: Program upload and overwrite")

    # TEST 2: Start executing

    await start()

    # Attempt to corrupt the program while running.
    # This write must be rejected.

    dut.sys_prog_addr.value = 2
    dut.sys_prog_data.value = 0xFC000000
    dut.sys_prog_we.value = 1

    await Timer(1, unit="ns")

    assert ready() == (0, 0)

    await tick()

    check_both(1)

    dut.sys_prog_we.value = 0

    dut._log.info("PASS: Running memory write protection")

    # TEST 3: Automatic instruction fetching

    expected_pc = [
        2, 3, 4, 5, 2,
        3, 4, 5, 2,
        3, 4, 5, 6,
        7, 9, 10,
    ]

    for address in expected_pc:

        await tick()

        check_both(
            address,
            halted=int(address == 10)
        )

    assert int(dut.sys64_flags.value) == 0xA
    assert int(dut.sys256_flags.value) == 0xA

    dut._log.info("PASS: Autonomous program execution")

    # TEST 4: Reset invalidates old program

    await reset()
    await start()
    await tick()

    check_both(0, halted=1, fault=1)

    dut._log.info("PASS: Reset invalidates old program")

    # TEST 5: Unprogrammed instruction address

    await reset()

    await load(0, 0x00000000)

    await start()
    await tick()

    check_both(1)

    await tick()

    check_both(1, halted=1, fault=1)

    dut._log.info("PASS: Unprogrammed address fault")

    # TEST 6: 64-word memory boundary

    await reset()

    await load(0, branch(0, 63))
    await load(63, 0x04000000)

    await start()
    await tick()

    check_both(63)

    await tick()

    check_both(64, halted=1)

    dut._log.info("PASS: 64-word memory boundary")

    # TEST 7: Different memory depths

    await reset()

    await load(0, branch(0, 255))

    # Address 255 only exists in the full
    # 256-instruction configuration.

    await load(
        255,
        0x04000000,
        expected=(0, 1)
    )

    await start()
    await tick()

    check_both(255)

    await tick()

    assert state(64) == (255, 1, 1)
    assert state(256) == (0, 1, 0)

    dut._log.info("PASS: Configurable memory depth")

    dut._log.info(
        "ALL TABS-14 PROGRAM MEMORY TESTS PASSED"
    )