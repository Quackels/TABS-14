<!---

This file is used to generate your project datasheet. Please fill in the information below and delete any unused
sections.

You can also include images in this folder and reference them in the markdown. Each image must be less than
512 kb in size, and the combined size of all images must be less than 1 MB.
-->

## How it works

TABS-14 (Timing-Adaptive Bit Sequencer) is a programmable
16-bit protocol-emulation processor with a hardware
Adaptive Timing Unit (ATU).

The ATU provides edge timestamping, interval measurement,
fixed-point period estimation, deadline scheduling and
adaptive fractional event generation.

The current physical configuration includes 64
programmable 32-bit instructions.

## How to test

Run the repository's cocotb simulation tests.

The physical interface test uploads instructions through
the external chip pins and verifies CPU execution,
GPIO operation, hardware deadlines and adaptive timing.

### Host programming mode

Set HOST_MODE high while the CPU is halted.

Each instruction is uploaded in a five-byte frame:
address, instruction byte 3, byte 2, byte 1, byte 0.

Present bytes on the bidirectional pins and assert LOAD
for each receiving clock cycle.

In host mode, START_SEL selects either processor
status (low) or the program counter (high).

Return HOST_MODE low and pulse START_SEL for one
clock cycle to begin execution.

During runtime, the bidirectional pins operate as GPIO.
ATU_EVENT exposes deadline and fractional scheduling
event pulses.

Host controls and programming data must meet clock
setup and hold requirements.

## External hardware

Tiny Tapeout demo board and a host capable of driving
the synchronous programming interface.