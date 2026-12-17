import cocotb
from cocotb.triggers import Timer


@cocotb.test()
async def test_control_flow(dut):

    if not hasattr(dut, "cf_pc"):
        dut._log.info("Control flow test is RTL-only")
        return

    async def tick():

        dut.clk.value = 0
        await Timer(10, unit="ns")

        dut.clk.value = 1
        await Timer(10, unit="ns")

        dut.clk.value = 0
        await Timer(10, unit="ns")

    def read_pc():
        return int(dut.cf_pc.value)

    # Initialize
    dut.clk.value = 0
    dut.rst_n.value = 0
    dut.cf_advance.value = 0
    dut.cf_branch_en.value = 0
    dut.cf_cond.value = 0
    dut.cf_target.value = 0
    dut.cf_zero.value = 0
    dut.cf_negative.value = 0
    dut.cf_carry.value = 0
    dut.cf_overflow.value = 0

    await tick()

    assert read_pc() == 0

    dut.rst_n.value = 1

    # TEST 1: Exhaustive branch condition testing
    for flags in range(16):

        z = (flags >> 3) & 1
        n = (flags >> 2) & 1
        c = (flags >> 1) & 1
        v = flags & 1

        dut.cf_zero.value = z
        dut.cf_negative.value = n
        dut.cf_carry.value = c
        dut.cf_overflow.value = v

        expected = [
            True,
            z == 1,
            z == 0,
            c == 1,
            c == 0,
            n == 1,
            n == 0,
            v == 1,
            v == 0,
            c == 1 and z == 0,
            c == 0 or z == 1,
            n == v,
            n != v,
            z == 0 and n == v,
            z == 1 or n != v,
            False,
        ]

        for enabled in (0, 1):

            dut.cf_branch_en.value = enabled

            for cond in range(16):

                dut.cf_cond.value = cond
                await Timer(1, unit="ns")

                actual = int(
                    dut.cf_take_branch.value
                )

                desired = int(
                    enabled and expected[cond]
                )

                assert actual == desired, (
                    f"Branch failure: "
                    f"flags={flags:04b}, "
                    f"condition={cond:X}, "
                    f"enabled={enabled}"
                )

    dut._log.info(
        "PASS: All 512 branch combinations"
    )

    # TEST 2: Sequential execution
    dut.cf_branch_en.value = 0
    dut.cf_advance.value = 1

    for address in range(1, 4):
        await tick()
        assert read_pc() == address

    dut._log.info("PASS: Sequential PC increment")

    # TEST 3: Stall overrides branch
    dut.cf_advance.value = 0
    dut.cf_branch_en.value = 1
    dut.cf_cond.value = 0
    dut.cf_target.value = 0xAA

    await tick()

    assert read_pc() == 3

    dut._log.info("PASS: PC stall")

    # TEST 4: Conditional branch not taken
    dut.cf_advance.value = 1
    dut.cf_cond.value = 1
    dut.cf_zero.value = 0

    await tick()

    assert read_pc() == 4

    dut._log.info("PASS: Branch not taken")

    # TEST 5: Conditional branch taken
    dut.cf_zero.value = 1

    await tick()

    assert read_pc() == 0xAA

    dut._log.info("PASS: Branch taken")

    # TEST 6: Unconditional jump
    dut.cf_cond.value = 0
    dut.cf_target.value = 0xFF

    await tick()

    assert read_pc() == 0xFF

    dut._log.info("PASS: Unconditional jump")

    # TEST 7: Address wraparound
    dut.cf_branch_en.value = 0

    await tick()

    assert read_pc() == 0

    dut._log.info("PASS: PC wraparound")

    # TEST 8: Reset priority
    dut.cf_branch_en.value = 1
    dut.cf_target.value = 0xAB

    await tick()

    assert read_pc() == 0xAB

    dut.rst_n.value = 0

    await tick()

    assert read_pc() == 0

    dut._log.info("PASS: Reset priority")

    dut._log.info("ALL CONTROL FLOW TESTS PASSED")