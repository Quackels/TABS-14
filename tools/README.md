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
is required. The host physical loader is a separate future milestone.

The pin-interface simulation checks every clock cycle of five payloads
(0x55, 0x00, 0xFF, 0xA5, 0x81), including start and stop bits and idle.

## UART receiver example

```sh
python3 tools/assembler.py examples/uart_rx.asm
python3 tools/assembler.py examples/uart_rx.asm --format frames -o uart_rx.frames
```

The receiver accepts one 8N1 frame on dedicated input ui[0] and halts.
Drive RX high before transmitting. The decoded byte appears on uio[7:0]
(all eight bidirectional pins are enabled as outputs in runtime mode).
Dedicated output uo[0] indicates a valid byte; uo[1] indicates a framing
error (low stop bit). Both flags remain low while waiting and receiving.
On a framing error the result bus stays zero. Reset and reload to receive
another frame. Do not externally drive the result pins in runtime mode.

This is a fixed-rate software receiver: polling detects the start bit,
a half-bit delay rejects short false starts, and exactly 434 clock cycles
separate subsequent data and stop samples. GPIO's two-stage synchronizer
and the three-instruction polling loop introduce a small start-alignment
delay. Balanced branches keep sampling independent of the data value.
At 50 MHz the nominal rate is about 115207 baud. No UART-specific RTL is
required; this is a baseline for future ATU-assisted timing comparisons.

The pin-interface test exercises five nominal payloads, faster and slower
senders (426 and 442 clocks per bit), startup with RX low, recovery from
a short false start, and a low stop bit. These are directed cases, not a
complete tolerance characterization.

## SPI master example

```sh
python3 tools/assembler.py examples/spi_master.asm
python3 tools/assembler.py examples/spi_master.asm --format frames -o spi_master.frames
```

The program makes one full-duplex SPI mode 0 (CPOL=0, CPHA=0) transfer,
MSB first. Change SPI_BYTE to select the transmitted byte. Pin mapping:

| Pin | Function |
|---|---|
| uo[0] | SCK (idle low) |
| uo[1] | MOSI |
| uo[2] | CS_N (active low) |
| ui[0] | MISO |
| uio[7:0] | Received byte, driven after chip select is released |

The result bus is enabled in runtime mode; do not externally drive it.
SCK has a 50-clock period (25 clocks high and 25 low), or 1 MHz at a
50 MHz CPU clock. MOSI is established before each rising edge. The program
reads MISO two CPU clocks after the rising edge through the two-stage
GPIO synchronizer. CS_N is held active for 25 clocks before the first
rising edge and after the final falling edge. Both data-dependent transmit
paths take equal time. CS_N is low during reset until the program sets
it high; there is no SCK activity in that interval. Reset/reload is
required for a new transaction.

The physical-pin test independently drives slave MISO on falling edges,
decodes MOSI on rising edges, checks every SCK transition and CS timing,
and verifies both transferred bytes for five different TX/RX pairs.
This example does not implement other SPI modes, continuous multi-byte
transfers, or a dedicated SPI RTL peripheral.
