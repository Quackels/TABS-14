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


class I2CSlave:
    """Resolve two open-drain wires with pull-ups and an independent slave."""

    def __init__(self, acks, stretch_after=None, stretch_cycles=0):
        self.acks = acks
        self.stretch_after = stretch_after
        self.stretch_cycles = stretch_cycles
        self.stretching = False
        self.release_requested = None
        self.stretched = None
        self.master_oe = 0
        self.slave_sda_low = False
        self.levels = 3  # Both pull-ups high
        self.starts = []
        self.stops = []
        self.rises = []
        self.falls = []
        self.bits = []

    def observe(self, cycle, oe, out):
        # A push-pull high drive is not valid on an I2C bus.
        assert out & 3 == 0
        assert oe & ~3 == 0
        old_scl = bool(self.levels & 1)
        old_sda = bool(self.levels & 2)

        # Begin stretching during a low phase, before the master releases SCL.
        if (oe & 1 and not self.master_oe & 1
                and len(self.rises) == self.stretch_after
                and self.release_requested is None):
            self.stretching = True

        if self.stretching and not oe & 1:
            if self.release_requested is None:
                self.release_requested = cycle
            if cycle - self.release_requested >= self.stretch_cycles:
                self.stretching = False
                self.stretched = cycle - self.release_requested

        scl = not (oe & 1 or self.stretching)

        if old_scl and not scl:
            self.falls.append(cycle)
            # Slave changes SDA only on the low phase, after eight bits.
            n = len(self.rises)
            if n % 9 == 8:
                self.slave_sda_low = self.acks[n // 9]
            elif n % 9 == 0:
                self.slave_sda_low = False

        sda = not (oe & 2 or self.slave_sda_low)

        if old_scl and scl:
            if old_sda and not sda:
                self.starts.append(cycle)
            elif not old_sda and sda:
                self.stops.append(cycle)

        if not old_scl and scl:
            if len(self.rises) % 9 == 8:
                assert not oe & 2, "Master did not release SDA for ACK"
            self.rises.append(cycle)
            self.bits.append(int(sda))

        self.master_oe = oe
        self.levels = int(scl) | (int(sda) << 1)

    def check(self, sent_bytes):
        # The final SCL rising edge is preparation for STOP, not data.
        expected = []
        for byte, ack in zip(sent_bytes, self.acks):
            expected.extend((byte >> i) & 1 for i in range(7, -1, -1))
            expected.append(int(not ack))
        assert self.bits == expected + [0], (self.bits, expected)
        assert len(self.starts) == len(self.stops) == 1
        assert len(self.rises) == len(self.falls) == len(expected) + 1
        assert self.falls[0] - self.starts[0] >= 250
        assert all(r - f >= 250 for r, f in zip(self.rises, self.falls))
        assert all(f - r >= 250 for r, f in zip(self.rises, self.falls[1:]))
        assert self.stops[0] - self.rises[-1] >= 250
        assert self.levels == 3 and self.master_oe == 0
        if self.stretch_after is not None:
            assert self.stretched == self.stretch_cycles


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

    # TEST 9: Software-defined full-duplex SPI master (mode 0).
    # A pin-level slave supplies MISO on the low phase, independently
    # receives MOSI on the rising edge, and checks exact clock timing.
    spi_template = (REPO_ROOT / "examples" / "spi_master.asm").read_text()
    assert spi_template.count(".equ SPI_BYTE, 0xA5") == 1

    for tx, rx in (
        (0xA5, 0x3C), (0x00, 0xFF), (0xFF, 0x00),
        (0x81, 0x96), (0x5A, 0x69),
    ):

        await reset()
        source = spi_template.replace(
            ".equ SPI_BYTE, 0xA5",
            f".equ SPI_BYTE, 0x{tx:02X}"
        )
        words = assemble(source)
        await load_program(words)
        await start()

        idle_seen = False
        select_cycle = None
        release_cycle = None
        rising = []
        falling = []
        received_by_slave = 0
        previous = int(dut.uo_out.value) & 7
        miso_bits = [(rx >> i) & 1 for i in range(7, -1, -1)]

        for cycle in range(500):

            await tick()

            pins = int(dut.uo_out.value) & 7
            sck = pins & 1
            mosi = (pins >> 1) & 1
            cs = (pins >> 2) & 1
            old_sck = previous & 1
            old_mosi = (previous >> 1) & 1
            old_cs = (previous >> 2) & 1

            if cs:
                idle_seen = True
                assert sck == 0, "SPI clock active while deselected"

            if idle_seen and old_cs and not cs:
                assert select_cycle is None
                assert sck == 0
                select_cycle = cycle
                dut.ui_in.value = miso_bits[0]

            if sck or old_sck:
                assert mosi == old_mosi, "MOSI changed outside low phase"

            if sck and not old_sck:
                assert select_cycle is not None and not cs
                assert release_cycle is None
                rising.append(cycle)
                received_by_slave = (received_by_slave << 1) | mosi

            if old_sck and not sck:
                assert select_cycle is not None and not cs
                falling.append(cycle)
                # The independent slave shifts its next bit on falling edges.
                if len(falling) < 8:
                    dut.ui_in.value = miso_bits[len(falling)]

            if select_cycle is not None and cs and not old_cs:
                assert release_cycle is None
                assert len(rising) == len(falling) == 8
                release_cycle = cycle

            if release_cycle is None:
                assert int(dut.uio_out.value) == 0

            previous = pins

        assert select_cycle is not None and release_cycle is not None
        assert rising == [select_cycle + 25 + 50*i for i in range(8)]
        assert falling == [select_cycle + 50 + 50*i for i in range(8)]
        assert release_cycle == select_cycle + 425
        assert received_by_slave == tx, "SPI MOSI data mismatch"
        assert int(dut.uio_out.value) == rx, "SPI MISO data mismatch"
        assert int(dut.uio_oe.value) == 0xFF
        assert int(dut.uo_out.value) & 7 == 4  # CS high; SCK and MOSI low
        assert await status() & 0xC0 == 0x40
        assert await pc() == len(words)

        dut._log.info(
            f"PASS: SPI mode 0 TX=0x{tx:02X}, RX=0x{rx:02X}, "
            "50 clocks/bit, 25 clocks high/low"
        )

    # TEST 10: Software-defined I2C write master.
    # Model pull-ups and an independent open-drain slave at the physical pins.
    i2c_template = (REPO_ROOT / "examples" / "i2c_master.asm").read_text()
    assert i2c_template.count(".equ ADDRESS_BYTE, 0xA0") == 1
    assert i2c_template.count(".equ DATA_BYTE, 0xA5") == 1

    # (address byte, payload, slave ACKs, stretch after N rises, clocks)
    i2c_cases = [
        (0xA0, 0xA5, (True, True), None, 0),
        (0xD2, 0x3C, (True, True), 0, 333),   # Stretch first data bit
        (0xA0, 0x00, (True, True), 8, 377),   # Stretch address ACK
        (0xA0, 0xFF, (False,), None, 0),      # Address NACK: no payload
        (0xD2, 0x81, (True, False), 18, 411), # Data NACK and stretch STOP
    ]

    for address, payload, acks, stretch_after, stretch_cycles in i2c_cases:

        await reset()
        source = i2c_template.replace(
            ".equ ADDRESS_BYTE, 0xA0", f".equ ADDRESS_BYTE, 0x{address:02X}"
        ).replace(
            ".equ DATA_BYTE, 0xA5", f".equ DATA_BYTE, 0x{payload:02X}"
        )
        words = assemble(source)
        await load_program(words)
        await start()

        bus = I2CSlave(acks, stretch_after, stretch_cycles)
        flags = 0

        for cycle in range(13000):
            dut.uio_in.value = bus.levels
            await tick()
            bus.observe(
                cycle, int(dut.uio_oe.value), int(dut.uio_out.value)
            )
            flags = int(dut.uo_out.value) & 3
            if flags:
                assert len(bus.stops) == 1, "Status published before STOP"
                break

        assert flags == (1 if all(acks) else 2), "I2C status/timeout"

        # Let HALT retire before switching to host status.
        for i in range(1, 4):
            dut.uio_in.value = bus.levels
            await tick()
            bus.observe(
                cycle + i, int(dut.uio_oe.value), int(dut.uio_out.value)
            )

        sent = [address, payload] if acks[0] else [address]
        bus.check(sent)
        assert await status() & 0xC0 == 0x40
        assert await pc() == len(words)

        dut._log.info(
            f"PASS: I2C address=0x{address >> 1:02X}, "
            f"data=0x{payload:02X}, ACKs={acks}, "
            f"stretch_after={stretch_after}, stretch={stretch_cycles}"
        )

    # TEST 11: ATU benchmark on physical pins, including at gate level.
    # Every mode receives exactly the same external timing waveform.
    import json
    from tools.atu_benchmark import stimulus, measure

    edges, stages = stimulus()
    benchmark = {}
    fixed_source = (REPO_ROOT / "examples" / "fixed_timing.asm").read_text()
    adaptive_source = (REPO_ROOT / "examples" / "atu_benchmark.asm").read_text()
    assert adaptive_source.count(".equ ATU_MODE, 5") == 1

    for mode in ("software_fixed", "atu_frozen", "atu_adaptive"):

        await reset()
        if mode == "software_fixed":
            source = fixed_source
            pulse_mask = 1
        else:
            source = adaptive_source.replace(
                ".equ ATU_MODE, 5",
                ".equ ATU_MODE, 1" if mode == "atu_frozen" else ".equ ATU_MODE, 5"
            )
            pulse_mask = 0x80

        words = assemble(source)
        await load_program(words)
        await start()

        events = []
        work_done = None
        previous_pulse = False

        for cycle in range(stages[-1]["end"] + 1):

            dut.ui_in.value = int(cycle in edges)
            await tick()

            value = int(dut.uo_out.value)
            pulse = bool(value & pulse_mask)
            if pulse:
                assert not previous_pulse, "Timing pulse exceeds one clock"
                events.append(cycle)
            previous_pulse = pulse

            if mode != "software_fixed" and value & 0x7F == 0x7F:
                if work_done is None:
                    work_done = cycle

        if mode == "software_fixed":
            assert await status() & 0xC0 == 0
            assert all(b - a == 64 for a, b in zip(events, events[1:]))
        else:
            assert work_done is not None
            # Pulses occur during independent work and after the CPU halts.
            assert sum(c < work_done for c in events) >= 4
            assert sum(c > work_done + 1 for c in events) >= 20
            assert int(dut.uo_out.value) & 0x7F == 0x7F
            assert await status() & 0xC0 == 0x40
            assert await pc() == len(words)

        benchmark[mode] = {
            stage["name"]: measure(events, stage) for stage in stages
        }

        dut._log.info("ATU_BENCHMARK %s", json.dumps({
            "mode": mode,
            "program_words": len(words),
            "work_done": work_done,
            "pulses_before_work_done": (
                sum(c < work_done for c in events) if work_done is not None else None
            ),
            "stages": benchmark[mode],
        }, sort_keys=True))
        dut._log.info("ATU_TRACE %s", json.dumps({
            "mode": mode, "output_event_cycles": events
        }))

    fixed = benchmark["software_fixed"]
    frozen = benchmark["atu_frozen"]
    adaptive = benchmark["atu_adaptive"]

    # Fractional accumulation must improve on rounding to 64 clocks.
    assert frozen["fractional"]["rate_error_pct"] < fixed["fractional"]["rate_error_pct"]
    assert adaptive["fractional"]["rate_error_pct"] < fixed["fractional"]["rate_error_pct"]
    assert frozen["fractional"]["gap_min"] == 64
    assert frozen["fractional"]["gap_max"] == 65

    for name, target in (("step_up", 80), ("step_down", 48)):
        # The frozen clock must not silently adapt. The software baseline
        # and frozen hardware both retain their original nominal rate.
        assert abs(frozen[name]["mean_period"] - 64.5) < 0.5
        result = adaptive[name]
        assert abs(result["mean_period"] - target) <= 1
        assert result["rate_error_pct"] < min(
            fixed[name]["rate_error_pct"], frozen[name]["rate_error_pct"]
        )
        assert result["convergence_clocks"] is not None
        assert result["convergence_clocks"] <= 30 * target

    assert abs(adaptive["jitter"]["mean_period"] - 64.5) <= 0.5
    dut._log.info("PASS: Comparative ATU frequency tracking and CPU independence")

    # TEST 12: Single-wire ATU-assisted UART autobaud receiver.
    # Use the SAME assembled program at all baud rates, with no software
    # period constant supplied. A 0x55 training frame supplies edge timing.
    autobaud_words = assemble(
        (REPO_ROOT / "examples" / "uart_autobaud.asm").read_text()
    )
    assert len(autobaud_words) == 64

    # (training period, payload period, payload, jitter, glitch, bad stop)
    autobaud_cases = [
        (64, 64, 0x96, False, False, False),
        (96, 96, 0x00, False, False, False),
        (128, 128, 0xFF, False, False, False),
        (192, 192, 0xA5, False, False, False),
        (96, 98, 0xC3, True, False, False),
        (128, 125, 0x81, True, True, False),
        (96, 96, 0x5A, False, False, True),
    ]

    for train_period, period, payload, jitter, glitch, bad_stop in autobaud_cases:

        await reset()
        await load_program(autobaud_words)
        await start()

        # The first falling edge must occur after ATU is armed.
        await drive_rx(1, 100)
        training_frame = [0] + [(0x55 >> i) & 1 for i in range(8)] + [1]

        for i, bit in enumerate(training_frame):
            width = train_period + ((-1 if i % 2 == 0 else 1) if jitter else 0)
            await drive_rx(bit, width)
            assert int(dut.uo_out.value) & 3 == 0
            assert int(dut.uio_out.value) == 0

        await drive_rx(1, 4 * train_period)
        assert int(dut.uio_oe.value) == 0xFF
        assert int(dut.uo_out.value) & 3 == 0
        assert int(dut.uio_out.value) == 0

        if glitch:
            await drive_rx(0, 8)
            await drive_rx(1, 2 * train_period)
            assert int(dut.uo_out.value) & 3 == 0

        data_frame = [0] + [(payload >> i) & 1 for i in range(8)]
        for bit in data_frame:
            await drive_rx(bit, period)
            assert int(dut.uo_out.value) & 3 == 0
            assert int(dut.uio_out.value) == 0

        await drive_rx(0 if bad_stop else 1, period)
        await drive_rx(1, 32)

        assert int(dut.uo_out.value) & 3 == (2 if bad_stop else 1)
        assert int(dut.uio_out.value) == (0 if bad_stop else payload)
        assert int(dut.uio_oe.value) == 0xFF
        assert await status() & 0xC0 == 0x40

        dut._log.info(
            f"PASS: ATU autobaud train={train_period}, data={period} clocks/bit, "
            f"payload=0x{payload:02X}, jitter={jitter}, "
            f"glitch={glitch}, bad_stop={bad_stop}"
        )

    # TEST 13: Host programmer using the same transaction plan as the
    # demo-board adapter. Verify the entire physical instruction capacity.
    from tools.assembler import program_frames
    from tools.host_programmer import session, HOST

    async def execute_host(frames, cycles):
        requests = session(frames, cycles)
        op, value = next(requests)
        host_driving = False
        dut.ena.value = 1

        while True:
            reply = None
            if op == "release":
                host_driving = False
                dut.uio_in.value = 0
            elif op == "ui":
                if not value & HOST:
                    assert not host_driving, "Host/runtime bus contention"
                dut.ui_in.value = value
            elif op == "reset":
                dut.rst_n.value = int(not value)
            elif op == "drive":
                assert int(dut.ui_in.value) & HOST
                assert int(dut.uio_oe.value) == 0
                dut.uio_in.value = value
                host_driving = True
            elif op == "clock":
                for _ in range(value):
                    await tick()
            elif op == "read_uo":
                reply = int(dut.uo_out.value)
            elif op == "read_uio":
                assert not host_driving
                reply = int(dut.uio_out.value)
            elif op == "result":
                return value
            else:
                raise AssertionError(op)
            # Let combinational pins settle before the next operation/read.
            await Timer(100, unit="ns")
            op, value = requests.send(reply)

    full_source = (
        "MOVI R1, 0x81\nWRCSR GPIO_OUT, R1\n"
        "MOVI R1, 1\nWRCSR GPIO_OE, R1\n"
        + "NOP\n" * 59 + "HALT\n"
    )
    full_words = assemble(full_source)
    assert len(full_words) == 64
    result = await execute_host(program_frames(full_words), 64)
    assert result["program_words"] == 64
    assert result["uo"] == 1
    assert result["uio_sample"] & 1 == 1
    assert result["status"]["halted"] and not result["status"]["fault"]
    assert result["status"]["frame_idle"]
    assert result["pc"] == 64
    assert int(dut.uio_oe.value) == 1
    dut._log.info("PASS: host programmer loaded all 64 physical words")

    # The same host utility exposes a real processor fault to the caller.
    result = await execute_host(program_frames([ILLEGAL]), 1)
    assert result["status"]["halted"] and result["status"]["fault"]
    assert result["pc"] == 0
    dut._log.info("PASS: host programmer reports execution faults")

    await reset()

    dut._log.info("ALL PHYSICAL INTERFACE TESTS PASSED")