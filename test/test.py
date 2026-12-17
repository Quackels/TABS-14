import cocotb
from cocotb.triggers import Timer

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
        dut.ui_in.value = 0
        dut.uio_in.value = 0

        dut.rst_n.value = 0

        await tick()
        await tick()

        dut.rst_n.value = 1

        await Timer(100, unit="ns")

        assert int(dut.uo_out.value) == 0
        assert int(dut.uio_oe.value) == 0xFC
        assert int(dut.uio_out.value) == 0x04

    async def load(address, instruction):

        frame = [
            address,
            (instruction >> 24) & 0xFF,
            (instruction >> 16) & 0xFF,
            (instruction >> 8) & 0xFF,
            instruction & 0xFF,
        ]

        for byte in frame:

            dut.ui_in.value = byte
            dut.uio_in.value = 1

            await tick()

        dut.uio_in.value = 0

    async def start():

        dut.uio_in.value = 2

        await tick()

        dut.uio_in.value = 0

    # TEST 1: Reset and pin configuration

    await reset()

    dut._log.info("PASS: Physical interface reset")

    # TEST 2: Upload a program via chip pins

    program = {
        0: 0xA0800005,  # MOVI R1, 5
        1: 0xA1000007,  # MOVI R2, 7
        2: 0x41940000,  # ADD R3, R1, R2
        3: 0xA430000C,  # CMPI R3, 12
        4: 0x08400006,  # BR EQ, 6
        5: 0xFC000000,  # Illegal instruction
        6: 0x04000000,  # HALT
    }

    for address, instruction in program.items():
        await load(address, instruction)

    assert int(dut.uo_out.value) == 0

    dut._log.info("PASS: Physical program upload")

    # TEST 3: Execute the uploaded program

    await start()

    assert int(dut.uio_out.value) == 0

    expected_pc = [1, 2, 3, 4, 6, 7]

    for address in expected_pc:

        await tick()

        assert int(dut.uo_out.value) == address

    # Z=1, C=1, halted=1, fault=0
    assert int(dut.uio_out.value) == 0xA4

    dut._log.info("PASS: Physical program execution")

    # TEST 4: Resume into unloaded memory

    await start()
    await tick()

    assert int(dut.uo_out.value) == 7

    # Z=1, C=1, halted=1, fault=1
    assert int(dut.uio_out.value) == 0xAC

    dut._log.info("PASS: Invalid memory fault")

    # TEST 5: Reset clears program validity

    await reset()
    await start()
    await tick()

    assert int(dut.uo_out.value) == 0
    assert int(dut.uio_out.value) == 0x0C

    dut._log.info("PASS: Reset invalidation")

    dut._log.info(
        "ALL TABS-14 PHYSICAL INTERFACE TESTS PASSED"
    )