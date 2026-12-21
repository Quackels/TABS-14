import cocotb
from cocotb.triggers import Timer


EDGE_CFG = 0x13

PERIOD_STATUS = 0x1B

FRAC_CMD = 0x1D
FRAC_STATUS = 0x1E

START_FROZEN = 1
STOP = 2
START_ADAPTIVE = 5

ACTIVE = 1
ADAPTIVE = 2
REJECTED = 4

MASK = 0xFFFFFFFF


@cocotb.test()
async def test_atu_fractional(dut):

    if not hasattr(dut, "atu_fractional_pulse"):
        return

    async def tick():

        dut.clk.value = 0
        await Timer(10, unit="ns")

        dut.clk.value = 1
        await Timer(10, unit="ns")

        dut.clk.value = 0
        await Timer(10, unit="ns")

    def now():
        return int(dut.atu_time_now.value)

    def pulse():
        return int(dut.atu_fractional_pulse.value)

    async def reset():

        dut.atu_gpio_sync.value = 0

        dut.atu_csr_we.value = 0
        dut.atu_csr_addr.value = 0
        dut.atu_csr_wdata.value = 0

        dut.rst_n.value = 0
        await tick()

        dut.rst_n.value = 1
        await Timer(1, unit="ns")

    async def write(addr, data):

        dut.atu_csr_addr.value = addr
        dut.atu_csr_wdata.value = data
        dut.atu_csr_we.value = 1

        await Timer(1, unit="ns")

        assert int(dut.atu_write_valid.value) == 1

        await tick()

        dut.atu_csr_we.value = 0

    async def read(addr):

        dut.atu_csr_addr.value = addr
        dut.atu_csr_we.value = 0

        await Timer(1, unit="ns")

        assert int(dut.atu_read_valid.value) == 1

        return int(dut.atu_csr_rdata.value)

    async def rise_at(target):

        dut.atu_gpio_sync.value = 0

        while now() < target:
            await tick()

        assert now() == target

        dut.atu_gpio_sync.value = 1
        await tick()

        dut.atu_gpio_sync.value = 0

    async def learn():

        await reset()

        await write(EDGE_CFG, 0x10)
        await tick()

        # Estimate evolves from 10 to 11 to 11.75.
        for target in [5, 15, 29, 43]:
            await rise_at(target)

        for _ in range(5):
            await tick()

        assert await read(PERIOD_STATUS) == 1
        assert now() == 49

    async def collect(count, change_at=None):

        events = []

        for _ in range(400):

            timestamp = now()

            # Inject a new external timing measurement.
            dut.atu_gpio_sync.value = int(
                timestamp == change_at
            )

            await tick()

            if pulse():
                events.append(timestamp)

                if len(events) == count:
                    break

        assert len(events) == count

        return events

    # TEST 1: Reset and invalid start.

    await reset()

    assert await read(FRAC_STATUS) == 0

    await write(FRAC_CMD, START_FROZEN)

    assert await read(FRAC_STATUS) == REJECTED
    assert pulse() == 0

    dut._log.info("PASS: Invalid start protection")

    # TEST 2: Frozen fractional scheduling.

    await learn()

    start = now()

    await write(FRAC_CMD, START_FROZEN)

    assert await read(FRAC_STATUS) == ACTIVE

    events = await collect(24, change_at=63)

    # Frozen mode must ignore the changing input period.
    expected = [
        start + (n * 3008) // 256
        for n in range(1, 25)
    ]

    assert events == expected

    dut._log.info("PASS: Fractional scheduling without drift")

    # TEST 3: Stop scheduler.

    await write(FRAC_CMD, STOP)

    assert await read(FRAC_STATUS) == 0

    for _ in range(20):

        await tick()
        assert pulse() == 0

    dut._log.info("PASS: Scheduler cancellation")

    # TEST 4: Adaptive scheduling.

    await learn()

    start = now()

    await write(FRAC_CMD, START_ADAPTIVE)

    assert await read(FRAC_STATUS) == (
        ACTIVE | ADAPTIVE
    )

    events = await collect(8, change_at=63)

    offsets = [event - start for event in events]

    # Period changes from 11.75 to 13.8125.
    # Existing fractional phase must be preserved.
    assert offsets == [
        11, 23, 37, 51, 64, 78, 92, 106
    ]

    dut._log.info("PASS: Autonomous timing adaptation")

    # TEST 5: Edge reconfiguration stops scheduler.

    await write(EDGE_CFG, 0x10)

    assert await read(FRAC_STATUS) == 0

    for _ in range(20):

        await tick()
        assert pulse() == 0

    dut._log.info("PASS: Reconfiguration protection")

    # TEST 6: Timestamp rollover.

    await learn()

    dut.unit_atu.time_hi.value = 0xFFFF
    dut.unit_atu.time_lo.value = 0xFFF0

    await Timer(1, unit="ns")

    start = now()

    await write(FRAC_CMD, START_FROZEN)

    events = await collect(3)

    expected = [
        (start + (n * 3008) // 256) & MASK
        for n in range(1, 4)
    ]

    assert events == expected

    dut._log.info("PASS: Rollover-safe fractional scheduling")

    await reset()

    dut._log.info("ALL FRACTIONAL SCHEDULER TESTS PASSED")