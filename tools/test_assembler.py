import unittest
from assembler import assemble, program_frames, AssemblyError


class AssemblerTests(unittest.TestCase):
    def test_opcode_encodings(self):
        vectors = {
            "NOP": 0x00000000, "HALT": 0x04000000,
            "ADD R3,R1,R2": 0x41940000,
            "SUB R3,R1,R2": 0x45940000,
            "AND R3,R1,R2": 0x49940000,
            "OR R3,R1,R2": 0x4D940000,
            "XOR R3,R1,R2": 0x51940000,
            "NOT R3,R1": 0x55900000,
            "SHL R3,R1": 0x59900000,
            "SHR R3,R1": 0x5D900000,
            "MOV R3,R2": 0x61840000,
            "CMP R1,R2": 0x64140000,
            "ADDI R3,R1,0xBEEF": 0x8190BEEF,
            "SUBI R3,R1,0xBEEF": 0x8590BEEF,
            "ANDI R3,R1,0xBEEF": 0x8990BEEF,
            "ORI R3,R1,0xBEEF": 0x8D90BEEF,
            "XORI R3,R1,0xBEEF": 0x9190BEEF,
            "MOVI R3,-1": 0xA180FFFF,
            "CMPI R1,0xBEEF": 0xA410BEEF,
            "RDCSR R3,ATU_PERIOD_STATUS": 0x0D80001B,
            "WRCSR ATU_FRAC_CMD,R1": 0x1010001D,
            "WAIT 0x3FFFFFF": 0xC3FFFFFF,
            "WAITR R7": 0xC4700000,
            ".WORD 0xFC000000": 0xFC000000,
        }
        for source, expected in vectors.items():
            with self.subTest(source=source):
                self.assertEqual(assemble(source), [expected])

    def test_all_branch_conditions(self):
        for n, cond in enumerate(
            "AL EQ NE CS CC MI PL VS VC HI LS GE LT GT LE".split()
        ):
            self.assertEqual(assemble(f"BR {cond}, 63"),
                             [0x0800003F | (n << 22)])

    def test_labels_constants_comments(self):
        self.assertEqual(assemble("""
            .equ value, 5
            start: movi r1, value ; initialization
            br eq, done
            jmp start # backward label
            done: halt
        """), [0xA0800005, 0x08400003, 0x08000000, 0x04000000])

    def test_frames(self):
        self.assertEqual(program_frames([0xA0800001, 0x04000000]),
                         bytes.fromhex("00 A0 80 00 01 01 04 00 00 00"))

    def test_memory_depth(self):
        self.assertEqual(len(assemble("NOP\n" * 64)), 64)
        self.assertEqual(assemble("JMP 255", depth=256), [0x080000FF])
        with self.assertRaises(AssemblyError):
            assemble("NOP\n" * 65)

    def test_invalid_inputs(self):
        for source in (
            "MOVI R8,0", "MOVI R1,65536", "WAIT -1",
            "WAIT 0x4000000", "BR ZZ,0", "BR EQ,missing",
            "JMP 64", "RDCSR R0,GPIO_SET", "WRCSR GPIO_IN,R1",
            "x: NOP\nx: HALT", "ADD R1,R2", "BOGUS", ".WORD -1",
        ):
            with self.subTest(source=source):
                with self.assertRaises(AssemblyError):
                    assemble(source)


if __name__ == "__main__":
    unittest.main()
