
# TABS-ISA v0.1

## Architecture

- Instruction width: 32 bits
- Data width: 16 bits
- General-purpose registers: R0–R7
- Program counter: 8 bits (provisional)
- Status flags: Z, N, C, V
- Addressing: instruction-word addressed
- All eight registers are writable.

## Register instruction format

| Bits | Field |
|---|---|
| 31:26 | Opcode |
| 25:23 | Destination register (Rd) |
| 22:20 | Source register A (Ra) |
| 19:17 | Source register B (Rb) |
| 16:0 | Reserved |

## Immediate instruction format

| Bits | Field |
|---|---|
| 31:26 | Opcode |
| 25:23 | Destination register (Rd) |
| 22:20 | Source register A (Ra) |
| 19:16 | Reserved |
| 15:0 | Immediate value |

## Opcode allocation

| Opcode | Instruction | Description |
|---|---|---|
| 0x00 | NOP | No operation |
| 0x01 | HALT | Stop execution |
| 0x02 | BR | Conditional branch |
| 0x03 | RDCSR | Read special register |
| 0x04 | WRCSR | Write special register |
| 0x10 | ADD | Register addition |
| 0x11 | SUB | Register subtraction |
| 0x12 | AND | Bitwise AND |
| 0x13 | OR | Bitwise OR |
| 0x14 | XOR | Bitwise XOR |
| 0x15 | NOT | Bitwise inversion |
| 0x16 | SHL | Logical left shift by one |
| 0x17 | SHR | Logical right shift by one |
| 0x18 | MOV | Register transfer |
| 0x19 | CMP | Register comparison |
| 0x20 | ADDI | Immediate addition |
| 0x21 | SUBI | Immediate subtraction |
| 0x22 | ANDI | Immediate AND |
| 0x23 | ORI | Immediate OR |
| 0x24 | XORI | Immediate XOR |
| 0x28 | MOVI | Load immediate |
| 0x29 | CMPI | Immediate comparison |
| 0x30 | WAIT | Immediate cycle delay |
| 0x31 | WAITR | Register-controlled cycle delay |

All unallocated opcodes are reserved.

## Operand conventions

Binary register operations:

    OP Rd, Ra, Rb

Binary immediate operations:

    OPI Rd, Ra, Imm16

Unary operations:

    OP Rd, Ra

MOV uses Rb as its source operand.

MOVI loads the 16-bit immediate into Rd.

CMP and CMPI update status flags without
writing to the register file.

Unused operand fields and reserved bits
must be encoded as zero.

## Status flags

- Z: Result is zero.
- N: Most significant result bit.
- C: Carry, no borrow, or shifted-out bit.
- V: Signed arithmetic overflow.

ALU instructions and comparisons update
the status flags.

Logical and MOV operations clear C and V.

Branches and execution-control instructions
preserve the status flags.

## Branch instruction format

| Bits | Field |
|---|---|
| 31:26 | Opcode (0x02) |
| 25:22 | Condition code |
| 21:8 | Reserved |
| 7:0 | Absolute target instruction address |

### Condition codes

| Code | Condition | Meaning |
|---|---|---|
| 0x0 | AL | Always |
| 0x1 | EQ | Z = 1 |
| 0x2 | NE | Z = 0 |
| 0x3 | CS | C = 1 |
| 0x4 | CC | C = 0 |
| 0x5 | MI | N = 1 |
| 0x6 | PL | N = 0 |
| 0x7 | VS | V = 1 |
| 0x8 | VC | V = 0 |
| 0x9 | HI | Unsigned greater than |
| 0xA | LS | Unsigned less than or equal |
| 0xB | GE | Signed greater than or equal |
| 0xC | LT | Signed less than |
| 0xD | GT | Signed greater than |
| 0xE | LE | Signed less than or equal |
| 0xF | Reserved | Invalid condition |

JMP is an assembly alias for BR with
condition AL.

## Special register instructions

| Bits | Field |
|---|---|
| 31:26 | Opcode |
| 25:23 | Destination register (RDCSR) |
| 22:20 | Source register (WRCSR) |
| 19:8 | Reserved |
| 7:0 | Special register address |

Special register assignments will be
defined during GPIO and timing subsystem
development.

## Timing instructions

WAIT uses bits 25:0 as an unsigned
26-bit cycle count.

WAITR uses Ra as a 16-bit cycle count.

A wait of N cycles prevents execution of
the following instruction for N additional
clock cycles.

A wait of zero introduces no extra delay.

Instruction fetch and execution overhead
must be documented separately.

Additional timing, capture, GPIO and event
instructions will be defined in a later
revision.

## Execution behavior

Reset clears the general-purpose registers,
status flags and program counter.

The processor remains halted after reset
until started by the host interface.

HALT stops instruction execution and leaves
the PC pointing to the next instruction.

Illegal instructions halt execution with
an illegal-instruction fault indication.

## Specification status

This is a preliminary ISA specification.

The register file and ALU are implemented
and verified. Instruction decoding and
processor execution are not yet implemented.

The specifications may be revised based
on verification, synthesis and area results.
