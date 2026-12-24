; TABS-14 ATU-assisted autobaud receiver: 8N1, LSB first.
; A 0x55 training byte precedes one payload byte on the same RX pin.
; Supported training period: 64..192 CPU clocks, with a four-bit idle guard.
; RX: ui[0]. Result: uio[7:0]. Valid: uo[0]. Framing error: uo[1].
; Start from reset (R2 and the GPIO output latch are initially zero).
; No baud-rate value is supplied to the program.
.equ RX_MASK, 1
.equ RESULT_OE, 0xFF
.equ RESULT_MSB, 0x4000
.equ VALID_MASK, 1
.equ ERROR_MASK, 2

; Establish an idle-high baseline before enabling both-edge capture.
initial_idle:
    RDCSR R3, GPIO_IN
    ANDI R3, R3, RX_MASK
    BR EQ, initial_idle

MOVI R1, 0x30
WRCSR ATU_EDGE_CFG, R1

; Wait for the first measured interval.
train:
    RDCSR R3, ATU_PERIOD_STATUS
    ANDI R3, R3, 1
    BR EQ, train

; Use the initial interval only to wait through the training byte.
WRCSR ATU_INTERVAL_SNAP, R0
RDCSR R5, ATU_TIME_LO
MOVI R4, 9
train_wait:
    WAITR R5
    SUBI R4, R4, 1
    BR NE, train_wait

; Read the learned Q24.8 period and round to the nearest CPU clock.
; The supported period range fits in the low snapshot word.
WRCSR ATU_PERIOD_SNAP, R0
RDCSR R5, ATU_TIME_LO
ADDI R5, R5, 128
SHR R5, R5
SHR R5, R5
SHR R5, R5
SHR R5, R5
SHR R5, R5
SHR R5, R5
SHR R5, R5
SHR R5, R5

; Derive variable WAITR counts, including instruction overhead.
MOV R6, R5
SHR R6, R6
SUBI R6, R6, 4
SUBI R7, R5, 4
SUBI R5, R5, 9

MOVI R1, RESULT_OE
WRCSR GPIO_OE, R1
MOVI R4, 8

; Qualify idle before accepting the actual payload frame.
wait_idle:
    RDCSR R3, GPIO_IN
    ANDI R3, R3, RX_MASK
    BR EQ, wait_idle

wait_start:
    RDCSR R3, GPIO_IN
    ANDI R3, R3, RX_MASK
    BR NE, wait_start

; Reject a short false start and sample the first data bit at its center.
WAITR R6
RDCSR R3, GPIO_IN
ANDI R3, R3, RX_MASK
BR NE, wait_start
WAITR R7

sample_bit:
    RDCSR R3, GPIO_IN
    SHR R2, R2
    ANDI R3, R3, RX_MASK
    BR EQ, zero_bit
    ORI R2, R2, RESULT_MSB
    JMP after_bit

zero_bit:
    NOP
    NOP

after_bit:
    SUBI R4, R4, 1
    WAITR R5
    BR NE, sample_bit

; Stop bit must be high.
RDCSR R3, GPIO_IN
ANDI R3, R3, RX_MASK
BR EQ, framing_error

ORI R2, R2, VALID_MASK
WRCSR GPIO_OUT, R2
HALT

framing_error:
    MOVI R2, ERROR_MASK
    WRCSR GPIO_OUT, R2
    HALT
