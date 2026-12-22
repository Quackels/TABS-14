; TABS-14 software UART receiver: 8N1, LSB first.
; 434 clocks per bit = 115207.37 baud at a 50 MHz clock.
; RX: ui[0]. Result: uio[7:0]. Valid: uo[0]. Framing error: uo[1].
; Receives one frame after idle high, then halts.
; GPIO input is synchronized by hardware; the start edge is polled.
.equ RX_MASK, 1
.equ RESULT_OE, 0xFF
.equ RESULT_MSB, 0x4000
.equ VALID_MASK, 1
.equ ERROR_MASK, 2
.equ HALF_WAIT, 213
.equ FIRST_WAIT, 430
.equ DATA_WAIT, 425

; Clear the output latch before enabling the result bus.
MOVI R2, 0
WRCSR GPIO_OUT, R2
MOVI R1, RESULT_OE
WRCSR GPIO_OE, R1
MOVI R4, 8

; Require an idle-high line before accepting a low start bit.
wait_idle:
    RDCSR R3, GPIO_IN
    ANDI R3, R3, RX_MASK
    BR EQ, wait_idle

wait_start:
    RDCSR R3, GPIO_IN
    ANDI R3, R3, RX_MASK
    BR NE, wait_start

; Confirm the start bit 217 clocks after detecting low.
; A short glitch returns to start polling without consuming data bits.
WAIT HALF_WAIT
RDCSR R3, GPIO_IN
ANDI R3, R3, RX_MASK
BR NE, wait_start

; First data sample is 434 clocks after the start-bit check.
WAIT FIRST_WAIT

sample_bit:
    RDCSR R3, GPIO_IN
    SHR R2, R2
    ANDI R3, R3, RX_MASK
    BR EQ, zero_bit

    ; Insert at bit 14 so the final byte occupies GPIO_OUT[14:7].
    ORI R2, R2, RESULT_MSB
    JMP after_bit

zero_bit:
    ; Equalize the zero and one paths so sampling is data-independent.
    NOP
    NOP

after_bit:
    SUBI R4, R4, 1
    WAIT DATA_WAIT
    BR NE, sample_bit

; The fall-through reads the stop bit exactly one bit cell later.
RDCSR R3, GPIO_IN
ANDI R3, R3, RX_MASK
BR EQ, framing_error

; Publish the byte and valid flag together.
ORI R2, R2, VALID_MASK
WRCSR GPIO_OUT, R2
HALT

framing_error:
    ; Do not publish a byte if the stop bit is low.
    MOVI R2, ERROR_MASK
    WRCSR GPIO_OUT, R2
    HALT
