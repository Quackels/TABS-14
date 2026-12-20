import cocotb
from cocotb.triggers import Timer


@cocotb.test()
async def test_csr(dut):

    if not hasattr(dut, "sys_gpio_dout"):
        dut._log.info("CSR test is RTL-only")
        return

    def movi(rd, value):
        return (0x28 << 26) | (rd << 23) | value

    def cmpi(ra, value):
        return (0x29 << 26) | (ra << 20) | value

    def rdcsr(rd, addr):
        return (0x03 << 26) | (rd << 23) | addr

    def wrcsr(addr, ra):
        return (0x04 << 26) | (ra << 20) | addr

    async def tick():
        dut.clk.value = 0
        await Timer(10, unit="ns")

        dut.clk.value = 1
        await Timer(10, unit="ns")

        dut.clk.value = 0
        await Timer(10, unit="ns")

    async def reset():

        dut.sys_start.value = 0
        dut.sys_prog_we.value = 0
        dut.sys_prog_addr.value = 0
        dut.sys_prog_data.value = 0

        dut.sys_gpio_din.value = 0
        dut.sys_gpio_bin.value = 0

        dut.rst_n.value = 0
        await tick()
        dut.rst_n.value = 1

        await Timer(1, unit="ns")

        assert int(dut.sys_gpio_dout.value) == 0
        assert int(dut.sys_gpio_bout.value) == 0
        assert int(dut.sys_gpio_boe.value) == 0

    async def load_program(program):

        for addr, word in enumerate(program):

            dut.sys_prog_addr.value = addr
            dut.sys_prog_data.value = word
            dut.sys_prog_we.value = 1

            await Timer(1, unit="ns")

            assert int(dut.sys64_ready.value) == 1

            await tick()

        dut.sys_prog_we.value = 0

    async def start():

        dut.sys_start.value = 1
        await tick()
        dut.sys_start.value = 0

    # TEST 1: Execute GPIO instructions

    await reset()

    dut.sys_gpio_din.value = 0x15
    dut.sys_gpio_bin.value = 0xA5

    expected_input = (0xA5 << 5) | 0x15

    program = [
        movi(1, 0x0081),
        cmpi(1, 0x0081),

        wrcsr(0x01, 1),  # GPIO_OUT
        rdcsr(2, 0x01),  # Read GPIO_OUT

        wrcsr(0x02, 2),  # GPIO_OE

        movi(4, 0x0001),
        wrcsr(0x04, 4),  # GPIO_CLR

        rdcsr(3, 0x00),  # GPIO_IN
        cmpi(3, expected_input),

        0x04000000,     # HALT
    ]

    await load_program(program)
    await start()

    for i in range(len(program)):

        await tick()

        assert int(dut.sys64_pc.value) == i + 1
        assert int(dut.sys64_fault.value) == 0

        # CSR operations preserve flags.
        if i in (2, 3, 4):
            assert int(dut.sys64_flags.value) == 0xA

        # Check output mapping.
        if i == 2:
            assert int(dut.sys_gpio_dout.value) == 1
            assert int(dut.sys_gpio_bout.value) == 1

        # Check CSR readback and direction control.
        if i == 4:
            assert int(dut.sys_gpio_boe.value) == 0x81

        # Check atomic output clearing.
        if i == 6:
            assert int(dut.sys_gpio_dout.value) == 0
            assert int(dut.sys_gpio_bout.value) == 1

    assert int(dut.sys64_halted.value) == 1
    assert int(dut.sys64_flags.value) == 0xA

    dut._log.info("PASS: CPU-driven GPIO execution")

    # TEST 2: Invalid CSR accesses

    invalid_instructions = [
        rdcsr(2, 0xFF),  # Unallocated address
        rdcsr(2, 0x03),  # Write-only register
        wrcsr(0x00, 1),  # Read-only register
        wrcsr(0xFF, 1),  # Unallocated address
    ]

    for invalid in invalid_instructions:

        await reset()

        await load_program([
            movi(1, 0x0080),
            wrcsr(0x01, 1),
            invalid,
        ])

        await start()

        await tick()
        await tick()
        await tick()

        assert int(dut.sys64_fault.value) == 1
        assert int(dut.sys64_halted.value) == 1
        assert int(dut.sys64_pc.value) == 2

        # Invalid writes must not alter GPIO.
        assert int(dut.sys_gpio_dout.value) == 0
        assert int(dut.sys_gpio_bout.value) == 1

    dut._log.info("PASS: Invalid CSR fault handling")

    await reset()

    dut._log.info("ALL TABS-14 CSR TESTS PASSED")