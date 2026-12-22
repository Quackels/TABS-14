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

    # TEST 7: Software-defined UART TX (8N1).
    # Sample every clock, not just bit centers.
    # This is a physical-pin test and also runs at gate level.
    bit_cycles = 434
    start_cycle = 439
    template = (REPO_ROOT / "examples" / "uart_tx.asm").read_text()
    assert template.count(".equ UART_BYTE, 0x55") == 1

    for payload in (0x55, 0x00, 0xFF, 0xA5, 0x81):

        await reset()

        source = template.replace(
            ".equ UART_BYTE, 0x55",
            f".equ UART_BYTE, 0x{payload:02X}"
        )
        words = assemble(source)
        await load_program(words)
        await start()

        trace = []
        for _ in range(start_cycle + 11 * bit_cycles + 4):
            await tick()
            trace.append(int(dut.uo_out.value) & 1)

        # Establish a full idle-high interval before the frame.
        assert trace[:3] == [0] * 3
        assert trace[3:start_cycle] == [1] * (start_cycle - 3)

        # Independent UART frame expectation.
        frame = [0] + [(payload >> i) & 1 for i in range(8)] + [1]

        for i, bit in enumerate(frame):
            begin = start_cycle + i * bit_cycles
            end = begin + bit_cycles
            assert trace[begin:end] == [bit] * bit_cycles, (
                f"UART TX 0x{payload:02X}, bit {i}: timing/data error"
            )

        # Decode the pin samples like a UART receiver.
        decoded = sum(
            trace[start_cycle + (i + 1) * bit_cycles + bit_cycles // 2] << i
            for i in range(8)
        )
        assert decoded == payload
        assert all(trace[start_cycle + 10 * bit_cycles:])
        assert await status() & 0xC0 == 0x40
        assert await pc() == len(words)

        dut._log.info(f"PASS: UART TX 0x{payload:02X}, 434 cycles/bit")

    # TEST 8: Software-defined UART RX (8N1).
    # Drive external serial frames through the physical RX pin.
    rx_source = (REPO_ROOT / "examples" / "uart_rx.asm").read_text()
    rx_words = assemble(rx_source)

    async def drive_rx(level, cycles):

        dut.ui_in.value = level

        for _ in range(cycles):
            await tick()

    # (payload, clocks/bit, idle clocks, initial-low, glitch, bad-stop)
    rx_cases = [
        (0x00, 434, 80, False, False, False),
        (0xFF, 434, 81, False, False, False),
        (0x55, 434, 82, False, False, False),
        (0xA5, 434, 83, False, False, False),
        (0x81, 434, 84, False, False, False),
        (0x96, 426, 85, False, False, False),  # Faster sender
        (0x69, 442, 86, False, False, False),  # Slower sender
        (0xC3, 434, 87, True, True, False),    # Idle qualification and glitch
        (0x5A, 434, 88, False, False, True),  # Invalid stop bit
    ]

    for payload, period, idle, initial_low, glitch, bad_stop in rx_cases:

        await reset()
        await load_program(rx_words)
        await start()

        if initial_low:
            await drive_rx(0, 500)
            assert int(dut.uo_out.value) & 3 == 0
            assert int(dut.uio_out.value) == 0

        await drive_rx(1, idle)
        assert int(dut.uio_oe.value) == 0xFF
        assert int(dut.uo_out.value) & 3 == 0

        if glitch:
            await drive_rx(0, 32)
            await drive_rx(1, 300)
            assert int(dut.uo_out.value) & 3 == 0
            assert int(dut.uio_out.value) == 0

        frame = [0] + [(payload >> i) & 1 for i in range(8)]

        for bit in frame:
            await drive_rx(bit, period)
            # Data and flags must not be published before the stop bit.
            assert int(dut.uo_out.value) & 3 == 0
            assert int(dut.uio_out.value) == 0

        await drive_rx(0 if bad_stop else 1, period)
        await drive_rx(1, 32)

        expected_flags = 2 if bad_stop else 1
        expected_data = 0 if bad_stop else payload

        assert int(dut.uio_oe.value) == 0xFF
        assert int(dut.uo_out.value) & 3 == expected_flags, (
            f"UART RX 0x{payload:02X}, {period} cycles/bit: flag error"
        )
        assert int(dut.uio_out.value) == expected_data, (
            f"UART RX 0x{payload:02X}, {period} cycles/bit: data error"
        )
        assert await status() & 0xC0 == 0x40

        dut._log.info(
            f"PASS: UART RX 0x{payload:02X}, {period} cycles/bit, "
            f"initial_low={initial_low}, glitch={glitch}, bad_stop={bad_stop}"
        )

    await reset()

    dut._log.info("ALL PHYSICAL INTERFACE TESTS PASSED")