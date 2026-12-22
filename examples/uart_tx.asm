; TABS-14 software UART transmitter: 8N1, LSB first.
; 434 clocks per bit = 115207.37 baud at a 50 MHz clock.
; TX is dedicated GPIO output 0. This demo owns the GPIO output register.
.equ UART_BYTE, 0x55
.equ TX_MASK, 1
.equ BIT_CYCLES, 434
.equ START_WAIT, 431
.equ DATA_WAIT, 428
.equ STOP_WAIT, 433

MOVI R1, TX_MASK
MOVI R2, UART_BYTE
MOVI R4, 8

; Establish an idle-high line before the start bit.
WRCSR GPIO_SET, R1
WAIT BIT_CYCLES
WRCSR GPIO_CLR, R1
WAIT START_WAIT

; Each loop iteration puts one bit on TX.
; Equalize the final bit-to-stop interval with a NOP.
send_bit:
    ANDI R3, R2, 1
    WRCSR GPIO_OUT, R3
    SHR R2, R2
    SUBI R4, R4, 1
    WAIT DATA_WAIT
    BR NE, send_bit
    NOP

; Stop bit and return to idle.
WRCSR GPIO_SET, R1
WAIT STOP_WAIT
HALT
