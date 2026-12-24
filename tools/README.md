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

## I2C write master example

```sh
python3 tools/assembler.py examples/i2c_master.asm
python3 tools/assembler.py examples/i2c_master.asm --format frames -o i2c_master.frames
```

The 63-word program sends START, a 7-bit address plus write bit, a slave
ACK, one data byte, another ACK, and STOP. Change ADDRESS_BYTE (address
shifted left by one; bit 0 must be zero) and DATA_BYTE to select the target
and payload. Defaults: address 0x50, payload 0xA5.

| Pin | Function |
|---|---|
| uio[0] | SCL (bidirectional open drain) |
| uio[1] | SDA (bidirectional open drain) |
| uo[0] | Both bytes acknowledged |
| uo[1] | Address or data NACK |

Use external pull-ups appropriate to the I/O supply voltage and bus
capacitance. Both output latches remain low; the program pulls a wire low
by enabling its driver and releases it by disabling the driver. No pin
ever actively drives high. A NACK terminates the transaction with STOP;
an address NACK prevents the payload from being sent.

The program holds SCL low and high for at least 250 CPU clocks each,
targeting approximately 100 kHz at a 50 MHz CPU clock (slightly slower
due to instruction overhead, polling and bus rise time). It polls the
synchronized physical SCL input before every high phase, ACK and STOP,
so a slave can stretch the clock. The testbench models ideal pull-ups
and a slave that changes ACK on the falling edge. It checks the actual
bus edges, all transmitted bits, both ACK/NACK paths and stretching
during a data bit, an ACK and STOP.

This is a single-master, one-data-byte write demonstration. It does not
implement reads, repeated START, multi-master arbitration or timeout
recovery. A device holding SCL low indefinitely will stall the program.
Run the program from reset for each transaction. Actual electrical rise
times and bus speed must be validated on the fabricated hardware.

## ATU timing benchmark

```sh
python3 tools/assembler.py examples/fixed_timing.asm
python3 tools/assembler.py examples/atu_benchmark.asm
```

Physical interface TEST 11 compares three reproducible configurations,
using the same external rising-edge waveform on ui[0]:

- Fixed software: nominal input period is known and rounded to 64
  clocks; one-cycle GPIO pulses on uo[0], four retired instructions
  per pulse, including WAIT and branch.
- Frozen fractional ATU: `ATU_MODE=1`, trained for the same initial
  interval as the adaptive mode and then frozen; pulses on uo[7].
- Adaptive fractional ATU: `ATU_MODE=5`, continuously updates its
  estimate and emits pulses on uo[7].

The waveform begins with 64/65 alternating clocks (mean 64.5), steps
to 80 clocks, steps to 48 clocks, then returns to mean 64.5 with a
deterministic jitter pattern. Both ATU modes execute an independent
127-increment workload, publish its result on uo[6:0], then halt.
The test verifies event pulses before and after workload completion.
The software loop continues running and cannot execute that workload
without modification.

CI logs include `ATU_BENCHMARK` JSON (metrics per mode/stage) and
`ATU_TRACE` JSON (raw output event cycles). The input waveform and metric
definitions are in tools/atu_benchmark.py. Steady-state measurements
use complete output gaps in the final 16 input intervals of each stage;
rate error is |target period / mean output period - 1| as a percentage.
Step convergence is the time to eight consecutive output gaps within
one clock of the new target, measured from the stage boundary.

This is a frequency/period-tracking comparison against a deliberately
simple fixed software baseline and a frozen fractional control. It is
not a phase-lock test, a comparison against optimized adaptive
software, or a measured silicon benchmark. Physical time and power
claims require additional verification.

## ATU-assisted UART autobaud receiver

```sh
python3 tools/assembler.py examples/uart_autobaud.asm
python3 tools/assembler.py examples/uart_autobaud.asm --format frames -o uart_autobaud.frames
```

The same 64-word program receives at several different baud rates without
a rate constant. Start from reset. Drive ui[0] high for at least 100 CPU
clocks after starting the program; send a standard 8N1 0x55 training byte;
hold idle high for four additional bit cells; then send one 8N1 payload
byte. Use a training period of 64..192 CPU clocks (about 781250..260417
baud at 50 MHz), with small timing variation.

Both-edge capture measures the alternating training waveform. The first
interval determines the training wait; the Q24.8 estimator continues
running during that wait. The program snapshots and rounds its learned
period to an integer clock and calculates three WAITR counts for
start validation, first data sampling and successive bit sampling.
The payload is not specified by the program. Valid/error and result
pins match the fixed UART receiver (uo[0], uo[1], uio[7:0]).

TEST 12 uses the identical binary at four nominal rates, plus cases with
training jitter, modest payload-rate changes, a false start and a bad
stop bit. This demonstrates one-frame autobaud using a defined preamble
and idle guard, not automatic arbitrary UART detection or continuous
phase tracking. No training timeout or out-of-range rejection is
implemented. The payload timing is fixed to the learned rate for that
frame; restart and retrain when changing rates.

## Tiny Tapeout demo-board host programmer

`host_programmer.py` is a MicroPython-compatible loader using the documented
[demo-board SDK](https://github.com/TinyTapeout/tt-micropython-firmware).
It shares the same pin transaction plan with the cocotb physical-interface
test. No additional microcontroller firmware is needed on an SDK-equipped
demo board.

On your computer:

```sh
python3 tools/assembler.py examples/timed_gpio.asm --format frames -o timed_gpio.frames
python3 -m unittest discover -s tools -p 'test_*.py' -v
```

On a compatible board with TABS-14 actually present, transfer
`tools/host_programmer.py` and `timed_gpio.frames` to its MicroPython
filesystem (for example using the SDK's documented mpremote workflow).
Select the project and control mode explicitly, then use the REPL:

```python
from ttboard.demoboard import DemoBoard
from ttboard.mode import RPMode
from host_programmer import run_file

tt = DemoBoard.get()
tt.shuttle.tt_um_quackels_tabs14.enable()
tt.mode = RPMode.ASIC_RP_CONTROL
result = run_file(tt, "/timed_gpio.frames", 20)
print(result)
```

Expected for this example: 8 program words, uo=1, PC=8, halted=True,
fault=False. The runtime uio sample is only meaningful for pins the
program enables as outputs (the timed GPIO example does not enable any).

The loader stops automatic clocking, resets the processor, checks status
and PC, sends five bytes per instruction with exactly one clock per byte,
releases every host uio driver, executes the requested number of clocks,
and returns runtime output, status and PC. A failed transfer can be
retried from reset; the loader does not claim instruction readback
(program-ready means load eligibility, not content verification).
Do not attach a peripheral that drives the programming bus; keep clock
control exclusive to the SDK and do not press the manual clock button.
The loader is intended for isolated bring-up, not real-time protocol
traffic. It restores the runtime pin selection after taking status and
leaves the automatic clock stopped. For real protocols use appropriate
external signaling and validated board clock configuration after upload.

The board adapter is checked against a fake SDK object and the pin
transaction plan is checked against actual RTL in TEST 13. The SDK-equipped
physical hardware has not been tested here.

## ATU randomized differential verification

The RTL-only module `test/test_atu_randomized.py` compares the actual ATU
against the unbounded-integer model in `tools/atu_reference.py`. Seeds
are fixed (0x7AB514, 0x7AB515, 0x7AB516) for reproducibility.

- Exact timestamp, interval and Q24.8 estimator comparisons across signed
  error, carry/borrow, range and 32-bit rollover boundaries.
- Modular deadline acceptance/rejection, short exact deadlines and
  cancellation. Values beyond the short horizon are checked for
  eligibility without simulating billions of clocks.
- Frozen fractional pulse trains, a 65535.5-clock period whose reload
  crosses the 16-bit countdown boundary, and live adaptive generation
  checked cycle-by-cycle with an independent absolute-time schedule.
- Reconfiguration during an in-flight estimator update and rejection of
  a valid but too-short period.

Timestamp deposits accelerate arithmetic boundary setup; every checked
fractional interval is then advanced using real simulator clock edges.
These are differential RTL tests, not formal proofs or gate-level tests.
The existing physical pin-interface suite remains the gate-level test.
