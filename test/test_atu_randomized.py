"""Seeded ATU differential tests (RTL-only via Makefile selection).

Timestamp deposits accelerate arithmetic boundary cases. They do not
simulate elapsed wall clocks or CDC behavior. Scheduler tests then run
the actual clock for every checked interval without counter deposits.
"""
import random
import sys
from pathlib import Path
import cocotb
from cocotb.triggers import Timer

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))
from tools.atu_reference import (
    MASK, period_update, deadline_class, frozen_offsets, fractional_reload,
)

EDGE_CFG = 0x13
EDGE_SNAPSHOT = 0x15
INTERVAL_SNAPSHOT = 0x16
DEADLINE_LO = 0x17
DEADLINE_HI = 0x18
DEADLINE_CMD = 0x19
DEADLINE_STATUS = 0x1A
PERIOD_STATUS = 0x1B
PERIOD_SNAP = 0x1C
FRAC_CMD = 0x1D
FRAC_STATUS = 0x1E
SEED = 0x7AB514


class ATU:
    def __init__(self, dut):
        assert hasattr(dut, "unit_atu"), "ATU differential test requires RTL"
        self.dut = dut

    async def tick(self, count=1):
        for _ in range(count):
            self.dut.clk.value = 0
            await Timer(10, unit="ns")
            self.dut.clk.value = 1
            await Timer(10, unit="ns")
            self.dut.clk.value = 0
            await Timer(10, unit="ns")

    def now(self):
        return int(self.dut.atu_time_now.value)

    def deadline_pulse(self):
        return int(self.dut.atu_deadline_pulse.value)

    def fractional_pulse(self):
        return int(self.dut.atu_fractional_pulse.value)

    async def reset(self):
        self.dut.atu_gpio_sync.value = 0
        self.dut.atu_csr_we.value = 0
        self.dut.atu_csr_addr.value = 0
        self.dut.atu_csr_wdata.value = 0
        self.dut.rst_n.value = 0
        await self.tick()
        self.dut.rst_n.value = 1
        await Timer(1, unit="ns")
        assert self.now() == 0

    async def write(self, addr, value=0):
        self.dut.atu_csr_addr.value = addr
        self.dut.atu_csr_wdata.value = value
        self.dut.atu_csr_we.value = 1
        await Timer(1, unit="ns")
        assert int(self.dut.atu_write_valid.value) == 1
        await self.tick()
        self.dut.atu_csr_we.value = 0

    async def read(self, addr):
        self.dut.atu_csr_we.value = 0
        self.dut.atu_csr_addr.value = addr
        await Timer(1, unit="ns")
        assert int(self.dut.atu_read_valid.value) == 1
        return int(self.dut.atu_csr_rdata.value)

    async def snapshot(self, addr):
        await self.write(addr)
        lo = await self.read(0x10)
        hi = await self.read(0x11)
        return (hi << 16) | lo

    async def jump(self, timestamp):
        # Test-only deposit into the free-running timebase. No force.
        timestamp &= MASK
        self.dut.unit_atu.time_hi.value = timestamp >> 16
        self.dut.unit_atu.time_lo.value = timestamp & 0xFFFF
        await Timer(1, unit="ns")
        assert self.now() == timestamp

    async def configure(self):
        await self.write(EDGE_CFG, 0x10)
        await self.tick()

    async def edge(self, timestamp):
        self.dut.atu_gpio_sync.value = 0
        await self.tick()
        await self.jump(timestamp)
        self.dut.atu_gpio_sync.value = 1
        await self.tick()
        self.dut.atu_gpio_sync.value = 0
        # Allow the complete estimator pipeline to retire before checking.
        await self.tick(6)

    async def learn(self, intervals):
        await self.reset()
        await self.configure()
        timestamp = 0xFFFFFFF0
        await self.edge(timestamp)
        estimate = None
        for delta in intervals:
            timestamp = (timestamp + delta) & MASK
            await self.edge(timestamp)
            estimate, valid = period_update(estimate, delta)
            assert valid
        assert await self.snapshot(PERIOD_SNAP) == estimate
        assert await self.read(PERIOD_STATUS) == 1
        return estimate, timestamp


@cocotb.test()
async def test_atu_randomized_estimator(dut):
    atu = ATU(dut)
    rng = random.Random(SEED)
    boundary = [
        0, 1, 0xFFFFFF, 1, 2, 0xFF, 0x100,
        0xFFFF, 0x10000, 0x10001, 0x7FFFFF, 0x800000,
        0xFFFFFF, 0x1000000, 0xFFFFFFFF,
    ]
    streams = [
        boundary + [rng.randrange(1, 0x1000000) for _ in range(96)],
        [0xFFFFFF, 1] + [rng.choice(boundary) for _ in range(32)],
    ]
    samples = 0

    for stream in streams:
        await atu.reset()
        await atu.configure()
        timestamp = 0xFFFFFFF0
        await atu.edge(timestamp)
        estimate = None
        range_error = False

        for delta in stream:
            timestamp = (timestamp + delta) & MASK
            await atu.edge(timestamp)
            estimate, accepted = period_update(estimate, delta)
            range_error |= not accepted
            context = f"seed={SEED:#x}, sample={samples}, delta={delta:#x}"
            assert await atu.snapshot(EDGE_SNAPSHOT) == timestamp, context
            assert await atu.snapshot(INTERVAL_SNAPSHOT) == delta, context
            assert await atu.snapshot(PERIOD_SNAP) == (estimate or 0), context
            expected_status = int(estimate is not None) | (8 if range_error else 0)
            assert await atu.read(PERIOD_STATUS) == expected_status, context
            samples += 1

    # Reconfiguration must cancel an in-flight estimate, not commit stale data.
    await atu.learn([16])
    await atu.tick()
    dut.atu_gpio_sync.value = 1
    await atu.tick()
    dut.atu_gpio_sync.value = 0
    await atu.tick(2)
    assert await atu.read(PERIOD_STATUS) & 2
    await atu.write(EDGE_CFG, 0x10)
    await atu.tick(5)
    assert await atu.read(PERIOD_STATUS) == 0
    assert await atu.snapshot(PERIOD_SNAP) == 0
    dut._log.info(
        f"PASS: {samples} exact Q24.8 interval/estimate checks, seed={SEED:#x}"
    )


@cocotb.test()
async def test_atu_randomized_deadlines(dut):
    atu = ATU(dut)
    rng = random.Random(SEED + 1)
    offsets = [0, 1, 2, 17, 64, 0x7FFFFFFF, 0x80000000,
               0x80000001, 0xFFFFFFFF]
    cases = [
        (base, delta) for base in (0, 0xFFFF, 0xFFFFFFFF)
        for delta in offsets
    ]
    cases += [
        (rng.randrange(0x100000000),
         rng.choice([rng.randrange(65), rng.randrange(0x100000000)]))
        for _ in range(64)
    ]

    for i, (arm_time, delta) in enumerate(cases):
        await atu.reset()
        # Two target-register writes precede ARM.
        await atu.jump((arm_time - 2) & MASK)
        target = (arm_time + delta) & MASK
        await atu.write(DEADLINE_LO, target & 0xFFFF)
        await atu.write(DEADLINE_HI, target >> 16)
        assert atu.now() == arm_time
        expected = deadline_class(arm_time, target)
        await atu.write(DEADLINE_CMD, 1)
        context = f"case={i}, arm={arm_time:#x}, delta={delta:#x}"

        if expected == "rejected":
            assert await atu.read(DEADLINE_STATUS) == 4, context
            assert atu.deadline_pulse() == 0, context
        elif expected == "immediate":
            assert await atu.read(DEADLINE_STATUS) == 2, context
            assert atu.deadline_pulse() == 1, context
            await atu.tick()
            assert atu.deadline_pulse() == 0, context
        else:
            assert await atu.read(DEADLINE_STATUS) == 1, context
            assert atu.deadline_pulse() == 0, context
            if delta <= 64:
                for n in range(1, delta + 1):
                    assert atu.now() == (arm_time + n) & MASK, context
                    await atu.tick()
                    assert atu.deadline_pulse() == int(n == delta), context
                assert await atu.read(DEADLINE_STATUS) == 2, context
                await atu.tick()
                assert atu.deadline_pulse() == 0, context
            else:
                # Test eligibility, not billions of elapsed clock cycles.
                for _ in range(3):
                    await atu.tick()
                    assert atu.deadline_pulse() == 0, context
                await atu.write(DEADLINE_CMD, 3)  # CANCEL beats ARM
                assert await atu.read(DEADLINE_STATUS) == 0, context

    dut._log.info(f"PASS: {len(cases)} modular deadline decisions, seed={SEED+1:#x}")


async def check_frozen(atu, period, count):
    # Ref compare uses absolute offsets, not the RTL's split downcounter.
    start = atu.now()
    await atu.write(FRAC_CMD, 1)
    assert await atu.read(FRAC_STATUS) == 1
    assert atu.fractional_pulse() == 0
    offsets = frozen_offsets(period, count)
    due = set(offsets)
    for offset in range(1, offsets[-1] + 2):
        assert atu.now() == (start + offset) & MASK
        await atu.tick()
        assert atu.fractional_pulse() == int(offset in due), (
            f"period={period}, offset={offset}, expected={offset in due}"
        )


@cocotb.test()
async def test_atu_randomized_fractional(dut):
    atu = ATU(dut)
    rng = random.Random(SEED + 2)

    for _ in range(12):
        intervals = [rng.randrange(8, 81) for _ in range(6)]
        period, _ = await atu.learn(intervals)
        await atu.jump(0xFFFFFFE0)
        await check_frozen(atu, period, 24)

    # 65535.5 clocks must alternate 65535/65536; the latter reload
    # carries into the upper countdown word. Run every real clock.
    period, _ = await atu.learn([65535, 65537])
    assert period == 65535 * 256 + 128
    await atu.jump(0xFFFF0000)
    await check_frozen(atu, period, 2)

    # An actual valid 1-clock estimate is too short for the scheduler.
    await atu.learn([1])
    await atu.write(FRAC_CMD, 1)
    assert await atu.read(FRAC_STATUS) == 4
    assert atu.fractional_pulse() == 0

    # Adaptive reference: independently track absolute due times and
    # Q24.8 update commits during an actual variable-rate edge stream.
    period, last = await atu.learn([10, 14, 14])
    start = atu.now()
    edge_time = last
    edge_offsets = {}
    for delta in [32] + [rng.randrange(10, 81) for _ in range(63)]:
        edge_time = (edge_time + delta) & MASK
        offset = (edge_time - start) & MASK
        assert 1 <= offset < 10000
        edge_offsets[offset] = delta

    commits = {offset + 5: delta for offset, delta in edge_offsets.items()}
    due, phase = divmod(period, 256)
    await atu.write(FRAC_CMD, 5)
    assert await atu.read(FRAC_STATUS) == 3
    count = 0
    for offset in range(1, max(edge_offsets) + 200):
        dut.atu_gpio_sync.value = int(offset in edge_offsets)
        expected_pulse = offset == due
        if expected_pulse:
            gap, phase = fractional_reload(period, phase)
            due += gap
            count += 1
        await atu.tick()
        assert atu.fractional_pulse() == int(expected_pulse), (
            f"seed={SEED+2:#x}, offset={offset}, next_due={due}"
        )
        # Estimator commits after the scheduler has sampled the old period
        # on that clock boundary. Four arithmetic stages follow capture.
        if offset in commits:
            period, accepted = period_update(period, commits[offset])
            assert accepted

    assert await atu.snapshot(PERIOD_SNAP) == period
    assert await atu.read(PERIOD_STATUS) == 1
    assert count >= 20
    dut._log.info(
        f"PASS: 288 randomized frozen pulses, 65536-clock reload, "
        f"{count} adaptive pulses against reference, seed={SEED+2:#x}"
    )
