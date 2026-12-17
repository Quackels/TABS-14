## How it works

TABS-14 is a programmable processor designed
for digital protocol emulation.

This exploratory revision contains a 16-bit
datapath, eight general-purpose registers,
32-bit instructions and 64-word writable
instruction memory.

The processor supports arithmetic, logic,
branching and autonomous instruction fetching.

## How to test

Reset the processor.

While halted, present five bytes using DATA0
through DATA7, with LOAD asserted for each
rising clock edge.

The first byte is the instruction address.
The remaining four bytes are the instruction,
most significant byte first.

Valid addresses are 0 through 63.

Deassert LOAD and pulse START to begin execution.

The dedicated outputs report the program
counter. The bidirectional outputs report
halt, fault and arithmetic status flags.

## External hardware

A synchronous external controller can load
programs through the temporary byte interface.

The final SPI programming interface, GPIO
subsystem and adaptive timing engine are
under development.