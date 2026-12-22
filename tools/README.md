# TABS-14 assembler

Python 3, standard library only. Run from the repository root.

```sh
python3 tools/assembler.py examples/timed_gpio.asm
python3 tools/assembler.py examples/timed_gpio.asm -o program.hex
python3 tools/assembler.py examples/timed_gpio.asm --format frames -o program.frames
python3 -m unittest discover -s tools -p 'test_assembler.py' -v
```

The default capacity is 64 words, matching the physical top-level. Use
`--depth 256` for the larger RTL-only configuration. Output formats:
`hex` (one 32-bit word per line), `bin` (big-endian words), and
`frames` (five bytes per instruction: address, then big-endian word).
Frame bytes are suitable for a host loader; the assembler does not drive
physical pins. Unprogrammed memory is not automatically padded.

## Syntax

Case-insensitive instruction names, symbol names and registers R0..R7.
Separate operands with commas or spaces. Comments begin with `; ` or
`#`. Labels are word addresses and can be forward or backward references;
`.equ NAME, VALUE` defines an integer or previously defined symbol.
Numbers use decimal or Python-style 0x/0b/0o prefixes. Immediate ALU
operands accept -32768..65535 and are encoded as 16-bit values.
Expressions and relocation are not supported.

| Instructions | Operands |
|---|---|
| NOP, HALT | none |
| ADD, SUB, AND, OR, XOR | Rd, Ra, Rb |
| NOT, SHL, SHR | Rd, Ra |
| MOV | Rd, Rb |
| CMP | Ra, Rb |
| ADDI, SUBI, ANDI, ORI, XORI | Rd, Ra, immediate |
| MOVI | Rd, immediate |
| CMPI | Ra, immediate |
| BR | condition, target |
| JMP | target (alias for BR AL) |
| RDCSR | Rd, address |
| WRCSR | address, Ra |
| WAIT | unsigned 26-bit count |
| WAITR | Ra (unsigned 16-bit count) |

Branch conditions: AL (always), EQ/NE, CS/CC, MI/PL, VS/VC,
HI/LS (unsigned), GE/LT and GT/LE (signed).

GPIO and ATU CSR names are defined in assembler.py. Invalid CSR access
directions are rejected. A literal address may be used in place of a CSR name.
`.word VALUE` emits a raw 32-bit word and bypasses instruction legality checks;
use only for deliberate low-level testing.

WAIT and WAITR retire once and insert the requested number of additional idle
cycles. Account for the instruction's own execution cycle when designing timing.

The physical interface simulation assembles examples/timed_gpio.asm and
uploads its words through the same pin-level program loader as the other tests.

## UART transmitter example

```sh
python3 tools/assembler.py examples/uart_tx.asm
python3 tools/assembler.py examples/uart_tx.asm --format frames -o uart_tx.frames
```

The 17-word program transmits one byte (UART_BYTE, initially 0x55) on
dedicated output uo[0], 8 data bits LSB first, no parity, one stop bit.
The bit cell is exactly 434 CPU clocks, corresponding to about
115207 baud at a 50 MHz clock. The WAIT constants account for instruction
execution overhead. The demo writes the GPIO output register, so other
GPIO output bits are cleared during transmission. No UART-specific RTL
is required. The receiving side and host physical loader are separate
future development milestones.

The pin-interface simulation checks every clock cycle of five payloads
(0x55, 0x00, 0xFF, 0xA5, 0x81), including start and stop bits and idle.
