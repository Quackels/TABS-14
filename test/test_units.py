
import random
import cocotb
from cocotb.triggers import Timer


@cocotb.test()
async def test_tabs_datapath(dut):

    # Unit modules exist only in RTL simulation
    if not hasattr(dut, "unit_we"):
        dut._log.info("Unit tests not applicable to gate-level simulation")
        return

    # Generate a clock pulse manually
    async def tick():
        dut.clk.value = 0
        await Timer(10, unit="ns")
        dut.clk.value = 1
        await Timer(10, unit="ns")
        dut.clk.value = 0
        await Timer(10, unit="ns")

    async def write_reg(addr, data):
        dut.unit_writeback.value = 0
        dut.unit_wr_addr.value = addr
        dut.unit_wr_data.value = data
        dut.unit_we.value = 1
        await tick()
        dut.unit_we.value = 0

    async def read_reg(addr):
        dut.unit_rd_a.value = addr
        await Timer(1, unit="ns")
        return int(dut.unit_a.value)

    # Initialize inputs
    dut.clk.value = 0
    dut.ena.value = 1
    dut.ui_in.value = 0
    dut.uio_in.value = 0
    dut.unit_we.value = 0
    dut.unit_wr_addr.value = 0
    dut.unit_wr_data.value = 0
    dut.unit_rd_a.value = 0
    dut.unit_rd_b.value = 0
    dut.unit_writeback.value = 0
    dut.unit_op.value = 0

    # TEST 1: Reset
    dut.rst_n.value = 0
    await tick()
    dut.rst_n.value = 1

    for i in range(8):
        assert await read_reg(i) == 0

    dut._log.info("PASS: Register reset")

    # TEST 2: Register addressing
    for i in range(8):
        await write_reg(i, i * 100)

    for i in range(8):
        assert await read_reg(i) == i * 100

    dut._log.info("PASS: Register addressing")

    # TEST 3: Write enable
    dut.unit_wr_addr.value = 3
    dut.unit_wr_data.value = 999
    dut.unit_we.value = 0
    await tick()

    assert await read_reg(3) == 300

    dut._log.info("PASS: Write enable")

    # TEST 4: ALU and register writeback
    await write_reg(1, 12)
    await write_reg(2, 5)

    dut.unit_rd_a.value = 1
    dut.unit_rd_b.value = 2
    dut.unit_op.value = 0

    await Timer(1, unit="ns")

    assert int(dut.unit_result.value) == 17

    dut.unit_wr_addr.value = 3
    dut.unit_writeback.value = 1
    dut.unit_we.value = 1

    await tick()
    dut.unit_we.value = 0

    assert await read_reg(3) == 17
    assert await read_reg(1) == 12
    assert await read_reg(2) == 5

    dut._log.info("PASS: ALU writeback")

    # TEST 5: Arithmetic and logic operations
    rng = random.Random(14)

    vectors = [
        (0, 0),
        (65535, 1),
        (32767, 1),
        (32768, 1),
        (0, 1),
        (65535, 65535),
    ]

    vectors += [
        (rng.randrange(65536), rng.randrange(65536))
        for _ in range(100)
    ]

    for a, b in vectors:
        await write_reg(1, a)
        await write_reg(2, b)

        dut.unit_rd_a.value = 1
        dut.unit_rd_b.value = 2

        expected = [
            a + b,
            a - b,
            a & b,
            a | b,
            a ^ b,
            ~a,
            a << 1,
            a >> 1,
            b,
        ]

        for op in range(9):
            dut.unit_op.value = op
            await Timer(1, unit="ns")

            result = expected[op] & 0xFFFF
            actual = int(dut.unit_result.value)

            assert actual == result, (
                f"ALU failure: op={op}, a={a}, b={b}"
            )

            assert int(dut.unit_zero.value) == int(result == 0)
            assert int(dut.unit_negative.value) == (result >> 15)

            carry = 0
            overflow = 0

            signed_a = a if a < 32768 else a - 65536
            signed_b = b if b < 32768 else b - 65536

            if op == 0:
                carry = int(a + b > 65535)
                signed_result = signed_a + signed_b
                overflow = int(
                    not -32768 <= signed_result <= 32767
                )

            elif op == 1:
                carry = int(a >= b)
                signed_result = signed_a - signed_b
                overflow = int(
                    not -32768 <= signed_result <= 32767
                )

            elif op == 6:
                carry = a >> 15

            elif op == 7:
                carry = a & 1

            assert int(dut.unit_carry.value) == carry
            assert int(dut.unit_overflow.value) == overflow

    dut._log.info("PASS: All ALU operations and flags")

    # TEST 6: Reset overrides write enable
    dut.unit_writeback.value = 0
    dut.unit_we.value = 1
    dut.unit_wr_addr.value = 0
    dut.unit_wr_data.value = 1234
    dut.rst_n.value = 0

    await tick()

    dut.unit_we.value = 0
    dut.rst_n.value = 1

    for i in range(8):
        assert await read_reg(i) == 0

    dut._log.info("PASS: Reset priority")
    dut._log.info("ALL TABS-14 DATAPATH TESTS PASSED")
