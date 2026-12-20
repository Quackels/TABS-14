import cocotb
from cocotb.triggers import Timer


TIME_LO = 0x10
TIME_HI = 0x11
EDGE_CFG = 0x13

PERIOD_STATUS = 0x1B
PERIOD_SNAP = 0x1C

VALID = 1
BUSY = 2
OVERRUN = 4
RANGE_ERROR = 8

SCALE = 256


@cocotb.test()
async def test_atu_period(dut):

    if not hasattr(dut, "atu_gpio_sync"):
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

    async def reset():

        dut.atu_gpio_sync.value = 0
        dut.atu_csr_we.value = 0
        dut.atu_csr_addr.value = 0
        dut.atu_csr_wdata.value = 0

        dut.rst_n.value = 0
        await tick()

        dut.rst_n.value = 1
        await Timer(1, unit="ns")

    async def write(addr, data=0):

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

    async def estimate():

        await write(PERIOD_SNAP)

        low = await read(TIME_LO)
        high = await read(TIME_HI)

        return (high << 16) | low

    async def settle():

        for _ in range(5):
            await tick()

    async def rise_at(target):

        dut.atu_gpio_sync.value = 0

        while now() < target:
            await tick()

        assert now() == target

        dut.atu_gpio_sync.value = 1
        await tick()

        dut.atu_gpio_sync.value = 0

    # TEST 1: Reset

    await reset()

    assert await read(PERIOD_STATUS) == 0
    assert await estimate() == 0

    # TEST 2: First interval initializes estimator

    await write(EDGE_CFG, 0x10)
    await tick()

    await rise_at(5)

    assert await read(PERIOD_STATUS) == 0

    await rise_at(15)
    await settle()

    assert await read(PERIOD_STATUS) == VALID
    assert await estimate() == 10 * SCALE

    dut._log.info("PASS: Initial period estimation")

    # TEST 3: Adapt to a longer period

    await rise_at(29)
    await settle()

    # 10 + (14 - 10)/4 = 11
    assert await estimate() == 11 * SCALE

    dut._log.info("PASS: Adaptive increase")

    # TEST 4: Preserve fractional timing

    await rise_at(43)
    await settle()

    # 11 + (14 - 11)/4 = 11.75
    assert await estimate() == 3008

    dut._log.info("PASS: Fractional precision")

    # TEST 5: Adapt to a shorter period

    await rise_at(51)
    await settle()

    # 11.75 + (8 - 11.75)/4 = 10.8125
    assert await estimate() == 2768
    assert await read(PERIOD_STATUS) == VALID

    dut._log.info("PASS: Adaptive decrease")

    # TEST 6: Out-of-range measurement

    dut.unit_atu.time_hi.value = 0x0101
    dut.unit_atu.time_lo.value = 0

    await Timer(1, unit="ns")

    dut.atu_gpio_sync.value = 1
    await tick()

    dut.atu_gpio_sync.value = 0

    await settle()

    assert await read(PERIOD_STATUS) == (
        VALID | RANGE_ERROR
    )

    # Invalid intervals must not corrupt the estimate.
    assert await estimate() == 2768

    dut._log.info("PASS: Range protection")

    # TEST 7: Estimator overrun detection

    await reset()

    # Capture both rising and falling edges.
    await write(EDGE_CFG, 0x30)
    await tick()

    for i in range(12):

        dut.atu_gpio_sync.value = 1 - (i % 2)
        await tick()

    for _ in range(8):
        await tick()

    assert await read(PERIOD_STATUS) == (
        VALID | OVERRUN
    )

    assert await estimate() == SCALE

    dut._log.info("PASS: Estimator overrun detection")

    # TEST 8: Reconfiguration clears estimator

    await write(EDGE_CFG, 0x10)
    await settle()

    assert await read(PERIOD_STATUS) == 0
    assert await estimate() == 0

    dut._log.info("PASS: Estimator reconfiguration")

    await reset()

    dut._log.info("ALL ATU PERIOD TESTS PASSED")