import cocotb
from cocotb.triggers import Timer

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))
from tools.assembler import assemble


HALT = 0x04000000
ILLEGAL = 0xFC000000


def imm(op, rd, ra, value):
    return (
        (op << 26)
        | (rd << 23)
        | (ra << 20)
        | (value & 0xFFFF)
    )


def movi(rd, value):
    return imm(0x28, rd, 0, value)


def cmpi(ra, value):
    return imm(0x29, 0, ra, value)


def branch(cond, target):
    return (0x02 << 26) | (cond << 22) | target


def rdcsr(rd, addr):
    return (0x03 << 26) | (rd << 23) | addr


def wrcsr(addr, ra):
    return (0x04 << 26) | (ra << 20) | addr


@cocotb.test()
async def test_project(dut):

    async def tick():

        dut.clk.value = 0
        await Timer(100, unit="ns")

        dut.clk.value = 1
        await Timer(100, unit="ns")

        dut.clk.value = 0
        await Timer(100, unit="ns")

    async def reset():

        dut.ena.value = 1
        dut.ui_in.value = 0x80
        dut.uio_in.value = 0

        dut.rst_n.value = 0

        await tick()
        await tick()

        dut.rst_n.value = 1
        await Timer(100, unit="ns")

        assert int(dut.uio_oe.value) == 0
        assert int(dut.uo_out.value) & 0xC0 == 0x40

    async def load_program(program):

        for address, word in enumerate(program):

            frame = [address] + list(
                word.to_bytes(4, "big")
            )

            for byte in frame:

                dut.ui_in.value = 0xA0
                dut.uio_in.value = byte

                await tick()

            dut.ui_in.value = 0x80

        dut.uio_in.value = 0

    async def start():

        dut.ui_in.value = 0x40
        dut.uio_in.value = 0

        await tick()

        dut.ui_in.value = 0

        await Timer(100, unit="ns")

    async def status():

        dut.ui_in.value = 0x80
        await Timer(100, unit="ns")

        return int(dut.uo_out.value)

    async def pc():

        dut.ui_in.value = 0xC0
        await Timer(100, unit="ns")

        return int(dut.uo_out.value)

    # TEST 1: Upload and execute an arithmetic program.

    await reset()

    program = [
        movi(1, 5),
        movi(2, 7),

        (0x10 << 26)
        | (3 << 23)
        | (1 << 20)
        | (2 << 17),

        cmpi(3, 12),
        branch(1, 6),

        ILLEGAL,

        movi(1, 0x0081),
        wrcsr(0x01, 1),

        movi(1, 1),
        wrcsr(0x02, 1),

        HALT,
    ]

    await load_program(program)
    await start()

    for _ in range(10):
        await tick()

    assert int(dut.uo_out.value) == 1
    assert int(dut.uio_out.value) == 1
    assert int(dut.uio_oe.value) == 1

    assert await status() & 0xC0 == 0x40
    assert await pc() == 11

    dut._log.info("PASS: Physical processor and GPIO execution")

    # TEST 2: Unprogrammed instruction fault.

    await start()
    await tick()

    assert await status() & 0xC0 == 0xC0

    dut._log.info("PASS: Unprogrammed instruction protection")

    # TEST 3: Reset clears program validity.

    await reset()
    await start()
    await tick()

    assert await status() & 0xC0 == 0xC0

    dut._log.info("PASS: Program invalidation on reset")

    # TEST 4: CPU-programmed hardware deadline.

    await reset()

    await load_program([
        wrcsr(0x12, 0),       # Snapshot timestamp
        rdcsr(1, 0x10),       # Read timestamp low
        imm(0x20, 1, 1, 20),  # Add 20 clock cycles
        wrcsr(0x17, 1),       # Set deadline low
        wrcsr(0x18, 0),       # Deadline high = 0
        movi(1, 1),
        wrcsr(0x19, 1),       # Arm deadline
        HALT,
    ])

    await start()

    events = []

    for cycle in range(30):

        await tick()

        if int(dut.uo_out.value) & 0x80:
            events.append(cycle)

    assert events == [20]
    assert await status() & 0xC0 == 0x40

    dut._log.info("PASS: Physical ATU deadline scheduling")

    # TEST 5: Adaptive timing through physical pins.

    await reset()

    await load_program([
        movi(1, 0x10),        # Rising edge on GPIO_IN0
        wrcsr(0x13, 1),

        rdcsr(2, 0x1B),       # Read estimator status
        imm(0x22, 2, 2, 1),   # Mask valid bit
        branch(1, 2),         # Wait until valid

        movi(1, 5),           # Adaptive start command
        wrcsr(0x1D, 1),

        movi(1, 1),
        wrcsr(0x03, 1),       # GPIO marker
        HALT,
    ])

    await start()

    events = []

    # Train with an external period of 12 cycles.
    for cycle in range(240):

        dut.ui_in.value = int(cycle % 12 == 0)

        await tick()

        if int(dut.uo_out.value) & 0x80:
            events.append(cycle)

    assert len(events) >= 6

    gaps = [
        b - a for a, b in zip(events, events[1:])
    ]

    assert gaps[-5:] == [12] * 5

    dut._log.info("PASS: Learned timing generation")

    # Change external period to 16 cycles.
    events = []

    for cycle in range(384):

        dut.ui_in.value = int(cycle % 16 == 0)

        await tick()

        if int(dut.uo_out.value) & 0x80:
            events.append(cycle)

    gaps = [
        b - a for a, b in zip(events, events[1:])
    ]

    assert len(gaps) >= 6
    assert all(gap in (15, 16) for gap in gaps[-6:])
    assert sum(gaps[-6:]) >= 94

    # GPIO marker confirms the CPU reached HALT.
    assert int(dut.uo_out.value) & 1
    assert await status() & 0xC0 == 0x40
    assert await pc() == 10

    dut._log.info("PASS: Autonomous external timing adaptation")

    # TEST 6: Deterministic GPIO timing.

    await reset()

    # Assemble source code instead of manually encoding this program.
    source = (REPO_ROOT / "examples" / "timed_gpio.asm").read_text()
    await load_program(assemble(source))

    await start()

    transitions = []
    previous = 0

    for cycle in range(20):

        await tick()

        current = int(dut.uo_out.value) & 1

        if current != previous:

            transitions.append(cycle)
            previous = current

    assert transitions == [2, 9, 14]

    assert await status() & 0xC0 == 0x40
    assert await pc() == 8

    dut._log.info("PASS: Deterministic GPIO timing")

    await reset()

    dut._log.info("ALL PHYSICAL INTERFACE TESTS PASSED")