import cocotb
from cocotb.triggers import Timer


DEADLINE_LO = 0x17
DEADLINE_HI = 0x18
DEADLINE_CMD = 0x19
DEADLINE_STATUS = 0x1A

ARM = 1
CANCEL = 2

ARMED = 1
DONE = 2
REJECTED = 4

MASK = 0xFFFFFFFF


@cocotb.test()
async def test_atu_deadline(dut):

    if not hasattr(dut, "atu_deadline_pulse"):
        dut._log.info("Deadline test is RTL-only")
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
        return int(dut.atu_deadline_pulse.value)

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

    async def set_target(target):

        target &= MASK

        await write(DEADLINE_LO, target & 0xFFFF)
        await write(DEADLINE_HI, target >> 16)

    async def status():
        return await read(DEADLINE_STATUS)

    # TEST 1: Reset

    await reset()

    assert await status() == 0
    assert pulse() == 0

    # TEST 2: Exact deadline execution

    target = now() + 10

    await set_target(target)
    await write(DEADLINE_CMD, ARM)

    assert await status() == ARMED

    while now() != target:

        await tick()
        assert pulse() == 0

    await tick()

    assert pulse() == 1
    assert await status() == DONE

    # Pulse must last only one cycle.
    await tick()

    assert pulse() == 0
    assert await status() == DONE

    dut._log.info("PASS: Exact deadline execution")

    # TEST 3: Cancel an armed deadline

    target = now() + 10

    await set_target(target)
    await write(DEADLINE_CMD, ARM)
    await write(DEADLINE_CMD, CANCEL)

    assert await status() == 0

    for _ in range(15):

        await tick()
        assert pulse() == 0

    dut._log.info("PASS: Deadline cancellation")

    # TEST 4: Reject a past deadline

    await set_target(now())
    await write(DEADLINE_CMD, ARM)

    assert await status() == REJECTED
    assert pulse() == 0

    dut._log.info("PASS: Past deadline rejection")

    # TEST 5: Immediate deadline

    target = (now() + 2) & MASK

    await set_target(target)

    assert now() == target

    await write(DEADLINE_CMD, ARM)

    assert pulse() == 1
    assert await status() == DONE

    await tick()

    assert pulse() == 0

    dut._log.info("PASS: Immediate deadline")

    # TEST 6: Reject ambiguous half-range deadline

    target = (now() + 2 + 0x80000000) & MASK

    await set_target(target)
    await write(DEADLINE_CMD, ARM)

    assert await status() == REJECTED

    dut._log.info("PASS: Scheduling horizon")

    # TEST 7: Timestamp rollover

    await reset()

    # RTL-only setup to avoid simulating billions of cycles.
    dut.unit_atu.time_hi.value = 0xFFFF
    dut.unit_atu.time_lo.value = 0xFFF0

    await Timer(1, unit="ns")

    assert now() == 0xFFFFFFF0

    await set_target(2)
    await write(DEADLINE_CMD, ARM)

    assert await status() == ARMED

    for _ in range(20):

        if now() == 2:
            break

        await tick()
        assert pulse() == 0

    assert now() == 2

    await tick()

    assert pulse() == 1
    assert await status() == DONE

    await tick()

    assert pulse() == 0

    dut._log.info("PASS: Rollover-safe scheduling")

    await reset()

    dut._log.info("ALL ATU DEADLINE TESTS PASSED")