import cocotb
from cocotb.triggers import Timer


ATU_TIME_LO = 0x10
ATU_TIME_HI = 0x11
ATU_SNAPSHOT = 0x12


@cocotb.test()
async def test_atu(dut):

    if not hasattr(dut, "atu_time_now"):
        dut._log.info("ATU test is RTL-only")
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

        assert now() == 0

    async def write(addr, valid=True):

        dut.atu_csr_addr.value = addr
        dut.atu_csr_wdata.value = 0
        dut.atu_csr_we.value = 1

        await Timer(1, unit="ns")

        assert int(dut.atu_write_valid.value) == int(valid)

        await tick()

        dut.atu_csr_we.value = 0

    async def read(addr, valid=True):

        dut.atu_csr_we.value = 0
        dut.atu_csr_addr.value = addr

        await Timer(1, unit="ns")

        assert int(dut.atu_read_valid.value) == int(valid)

        return int(dut.atu_csr_rdata.value)

    async def read_snapshot():

        low = await read(ATU_TIME_LO)
        high = await read(ATU_TIME_HI)

        return (high << 16) | low

    # TEST 1: Reset

    await reset()

    assert await read_snapshot() == 0

    dut._log.info("PASS: ATU reset")

    # TEST 2: Free-running counter

    for i in range(1, 6):

        await tick()

        assert now() == i

    dut._log.info("PASS: Free-running timestamp")

    # TEST 3: Atomic snapshot

    await write(ATU_SNAPSHOT)

    assert now() == 6
    assert await read_snapshot() == 5

    # Live time advances, snapshot remains stable.

    for _ in range(8):
        await tick()

    assert now() == 14
    assert await read_snapshot() == 5

    dut._log.info("PASS: Atomic timestamp snapshot")

    # TEST 4: Invalid register access

    await write(ATU_TIME_LO, valid=False)
    await write(ATU_TIME_HI, valid=False)
    await write(0xFF, valid=False)

    assert await read(0xFF, valid=False) == 0
    assert await read(ATU_SNAPSHOT, valid=False) == 0

    assert await read_snapshot() == 5

    dut._log.info("PASS: Invalid CSR access")

    # TEST 5: Lower counter rollover

    for _ in range(0xFFFF - now()):
        await tick()

    assert now() == 0x0000FFFF

    await write(ATU_SNAPSHOT)

    assert now() == 0x00010000

    # Snapshot must retain the pre-rollover value.
    assert await read_snapshot() == 0x0000FFFF

    await write(ATU_SNAPSHOT)

    assert now() == 0x00010001
    assert await read_snapshot() == 0x00010000

    dut._log.info("PASS: Counter carry and rollover")

    # TEST 6: Reset recovery

    await reset()

    assert await read_snapshot() == 0
    assert now() == 0

    dut._log.info("PASS: ATU reset recovery")

    dut._log.info("ALL TABS-14 ATU TESTS PASSED")