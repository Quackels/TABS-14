import cocotb
from cocotb.triggers import Timer


GPIO_IN     = 0x00
GPIO_OUT    = 0x01
GPIO_OE     = 0x02
GPIO_SET    = 0x03
GPIO_CLR    = 0x04
GPIO_XOR    = 0x05
GPIO_OE_SET = 0x06
GPIO_OE_CLR = 0x07


@cocotb.test()
async def test_gpio(dut):

    if not hasattr(dut, "gpio_dout"):
        dut._log.info("GPIO test is RTL-only")
        return

    async def tick():

        dut.clk.value = 0
        await Timer(10, unit="ns")

        dut.clk.value = 1
        await Timer(10, unit="ns")

        dut.clk.value = 0
        await Timer(10, unit="ns")

    async def write(addr, data, valid=True):

        dut.gpio_csr_addr.value = addr
        dut.gpio_csr_wdata.value = data
        dut.gpio_csr_we.value = 1

        await Timer(1, unit="ns")

        assert int(dut.gpio_write_valid.value) == int(valid)

        await tick()

        dut.gpio_csr_we.value = 0

    async def read(addr, valid=True):

        dut.gpio_csr_we.value = 0
        dut.gpio_csr_addr.value = addr

        await Timer(1, unit="ns")

        assert int(dut.gpio_read_valid.value) == int(valid)

        return int(dut.gpio_csr_rdata.value)

    async def reset():

        dut.gpio_din.value = 0
        dut.gpio_bin.value = 0

        dut.gpio_csr_we.value = 0
        dut.gpio_csr_addr.value = 0
        dut.gpio_csr_wdata.value = 0

        dut.rst_n.value = 0
        await tick()

        dut.rst_n.value = 1
        await Timer(1, unit="ns")

    # TEST 1: Reset safety

    await reset()

    assert int(dut.gpio_dout.value) == 0
    assert int(dut.gpio_bout.value) == 0
    assert int(dut.gpio_boe.value) == 0

    assert await read(GPIO_IN) == 0
    assert await read(GPIO_OUT) == 0
    assert await read(GPIO_OE) == 0

    dut._log.info("PASS: Reset safety")

    # TEST 2: Register access and pin mapping

    await write(GPIO_OUT, 0xFFFF)

    assert await read(GPIO_OUT) == 0x7FFF
    assert int(dut.gpio_dout.value) == 0x7F
    assert int(dut.gpio_bout.value) == 0xFF

    await write(GPIO_OUT, 0x1234)

    assert await read(GPIO_OUT) == 0x1234
    assert int(dut.gpio_dout.value) == 0x34
    assert int(dut.gpio_bout.value) == 0x24

    dut._log.info("PASS: Register access")

    # TEST 3: Atomic output operations

    await write(GPIO_OUT, 0x0008)

    await write(GPIO_SET, 0x0001)
    assert await read(GPIO_OUT) == 0x0009

    await write(GPIO_CLR, 0x0008)
    assert await read(GPIO_OUT) == 0x0001

    await write(GPIO_XOR, 0x0003)
    assert await read(GPIO_OUT) == 0x0002

    # Verify upper output bits

    await write(GPIO_SET, 0x4000)
    assert await read(GPIO_OUT) == 0x4002

    await write(GPIO_CLR, 0x4000)
    assert await read(GPIO_OUT) == 0x0002

    dut._log.info("PASS: Atomic operations")

    # TEST 4: Direction control

    await write(GPIO_OE, 0xFFFF)

    assert await read(GPIO_OE) == 0xFF
    assert int(dut.gpio_boe.value) == 0xFF

    await write(GPIO_OE, 0x55)
    await write(GPIO_OE_SET, 0x80)

    assert await read(GPIO_OE) == 0xD5

    await write(GPIO_OE_CLR, 0x01)

    assert await read(GPIO_OE) == 0xD4
    assert int(dut.gpio_boe.value) == 0xD4

    dut._log.info("PASS: Direction control")

    # TEST 5: Two-stage input synchronization

    await reset()

    dut.gpio_din.value = 0x15
    dut.gpio_bin.value = 0xA5

    expected = (0xA5 << 5) | 0x15

    assert await read(GPIO_IN) == 0

    await tick()

    assert await read(GPIO_IN) == 0

    await tick()

    assert await read(GPIO_IN) == expected

    # Verify falling transitions

    dut.gpio_din.value = 0
    dut.gpio_bin.value = 0

    await tick()

    assert await read(GPIO_IN) == expected

    await tick()

    assert await read(GPIO_IN) == 0

    dut._log.info("PASS: Input synchronization")

    # TEST 6: Invalid CSR access

    await write(GPIO_OUT, 0x1234)
    await write(GPIO_OE, 0x55)

    await write(0xFF, 0xFFFF, valid=False)
    await write(GPIO_IN, 0xFFFF, valid=False)

    assert await read(0xFF, valid=False) == 0

    for addr in range(0x03, 0x08):
        assert await read(addr, valid=False) == 0

    assert await read(GPIO_OUT) == 0x1234
    assert await read(GPIO_OE) == 0x55

    dut._log.info("PASS: Invalid CSR access")

    # TEST 7: Open-drain operation

    await reset()

    # Bidirectional pin 0 corresponds to
    # bit 7 of GPIO_OUT.

    await write(GPIO_CLR, 0x0080)

    # Drive the line low

    await write(GPIO_OE_SET, 0x01)

    assert int(dut.gpio_bout.value) & 1 == 0
    assert int(dut.gpio_boe.value) & 1 == 1

    # Release the line

    await write(GPIO_OE_CLR, 0x01)

    assert int(dut.gpio_boe.value) & 1 == 0

    dut._log.info("PASS: Open-drain operation")

    # Final reset recovery

    await write(GPIO_OUT, 0x7FFF)
    await write(GPIO_OE, 0xFF)

    await reset()

    assert await read(GPIO_OUT) == 0
    assert await read(GPIO_OE) == 0

    dut._log.info("PASS: Reset recovery")

    dut._log.info("ALL TABS-14 GPIO TESTS PASSED")