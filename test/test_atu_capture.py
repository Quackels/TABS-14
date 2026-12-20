import cocotb
from cocotb.triggers import Timer


TIME_LO = 0x10
TIME_HI = 0x11
EDGE_CFG = 0x13
EDGE_STATUS = 0x14
EDGE_SNAPSHOT = 0x15
INTERVAL_SNAPSHOT = 0x16


@cocotb.test()
async def test_atu_capture(dut):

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

    async def snapshot(addr):

        await write(addr)

        low = await read(TIME_LO)
        high = await read(TIME_HI)

        return (high << 16) | low

    # TEST 1: Reset

    await reset()

    assert await read(EDGE_STATUS) == 0

    # TEST 2: Rising-edge capture

    await write(EDGE_CFG, 0x10)
    await tick()

    assert await read(EDGE_STATUS) == 4

    # Unselected pin must not trigger capture.
    dut.atu_gpio_sync.value = 2
    await tick()

    assert await read(EDGE_STATUS) == 4

    # Rising edge on selected pin 0.
    dut.atu_gpio_sync.value = 3

    first = now()
    await tick()

    assert await read(EDGE_STATUS) == 5
    assert await snapshot(EDGE_SNAPSHOT) == first

    dut._log.info("PASS: Programmable rising-edge capture")

    # TEST 3: Measure interval

    # Falling edge must be ignored.
    dut.atu_gpio_sync.value = 2
    await tick()

    for _ in range(10):
        await tick()

    assert await snapshot(EDGE_SNAPSHOT) == first

    # Second rising edge.
    dut.atu_gpio_sync.value = 3

    second = now()
    await tick()

    # Interval calculation requires one additional cycle.
    assert await read(EDGE_STATUS) == 5

    await tick()

    assert await read(EDGE_STATUS) == 7

    assert await snapshot(EDGE_SNAPSHOT) == second
    assert await snapshot(INTERVAL_SNAPSHOT) == second - first

    dut._log.info("PASS: Autonomous interval measurement")

    # TEST 4: Falling-edge detection on pin 12

    await reset()

    dut.atu_gpio_sync.value = 1 << 12

    await write(EDGE_CFG, 0x2C)
    await tick()

    # Reconfiguration must not generate a false edge.
    assert await read(EDGE_STATUS) == 4

    dut.atu_gpio_sync.value = 0

    falling = now()
    await tick()

    assert await snapshot(EDGE_SNAPSHOT) == falling

    dut._log.info("PASS: Falling-edge capture and reconfiguration")

    # TEST 5: Back-to-back edges

    await reset()

    await write(EDGE_CFG, 0x33)
    await tick()

    dut.atu_gpio_sync.value = 1 << 3
    await tick()

    dut.atu_gpio_sync.value = 0
    await tick()

    dut.atu_gpio_sync.value = 1 << 3
    await tick()

    await tick()

    assert await snapshot(INTERVAL_SNAPSHOT) == 1

    dut._log.info("PASS: Back-to-back edge measurement")

    # TEST 6: Interval across lower-counter rollover

    await reset()

    await write(EDGE_CFG, 0x10)
    await tick()

    for _ in range(0xFFFE - now()):
        await tick()

    dut.atu_gpio_sync.value = 1

    first = now()
    await tick()

    dut.atu_gpio_sync.value = 0
    await tick()

    await tick()
    await tick()

    dut.atu_gpio_sync.value = 1

    second = now()
    await tick()
    await tick()

    assert first == 0xFFFE
    assert second == 0x10002

    assert await snapshot(INTERVAL_SNAPSHOT) == 4

    dut._log.info("PASS: Rollover-safe interval subtraction")

    # TEST 7: Invalid pin selection

    await write(EDGE_CFG, 0x3F)
    await tick()

    assert await read(EDGE_STATUS) == 0

    dut._log.info("PASS: Invalid pin selection")

    await reset()

    dut._log.info("ALL ATU CAPTURE TESTS PASSED")