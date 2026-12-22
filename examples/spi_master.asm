; TABS-14 software SPI master: mode 0 (CPOL=0, CPHA=0), MSB first.
; One full-duplex byte at 50 CPU clocks per SCK period (1 MHz at 50 MHz).
; SCK: uo[0], MOSI: uo[1], CS_N: uo[2], MISO: ui[0].
; Received byte is published on uio[7:0] after chip select is released.
; The demo owns the GPIO output register and the bidirectional pins.
.equ SPI_BYTE, 0xA5
.equ SCK_MASK, 1
.equ MOSI_MASK, 2
.equ CS_MASK, 4
.equ RESULT_OE, 0xFF
.equ TX_MSB, 0x80
.equ IDLE_WAIT, 24
.equ LOW_WAIT, 18
.equ HIGH_WAIT, 16
.equ CS_HOLD_WAIT, 22

; Establish SCK low, MOSI low and CS high before the transaction.
MOVI R7, CS_MASK
WRCSR GPIO_OUT, R7
MOVI R1, SCK_MASK
MOVI R6, MOSI_MASK
MOVI R2, SPI_BYTE
MOVI R4, 8
MOVI R5, 0
MOVI R0, RESULT_OE
WRCSR GPIO_OE, R0
WAIT IDLE_WAIT

WRCSR GPIO_CLR, R7
NOP

transfer_bit:
    ; Present the next MOSI bit during the low phase.
    ANDI R3, R2, TX_MSB
    BR EQ, tx_zero
    WRCSR GPIO_SET, R6
    JMP tx_ready

tx_zero:
    WRCSR GPIO_CLR, R6
    NOP

tx_ready:
    ; Both data paths take the same time.
    WAIT LOW_WAIT
    WRCSR GPIO_SET, R1

    ; Read two CPU clocks after the rising edge to account for
    ; the two-stage GPIO input synchronizer.
    NOP
    RDCSR R3, GPIO_IN
    ANDI R3, R3, 1
    SHL R5, R5
    OR R5, R5, R3
    SHL R2, R2
    SUBI R4, R4, 1

    WAIT HIGH_WAIT
    WRCSR GPIO_CLR, R1
    BR NE, transfer_bit

; Hold chip select low for another half-period after the final fall.
WAIT CS_HOLD_WAIT
WRCSR GPIO_SET, R7

; Move the received byte into GPIO_OUT[14:7].
SHL R5, R5
SHL R5, R5
SHL R5, R5
SHL R5, R5
SHL R5, R5
SHL R5, R5
SHL R5, R5
ORI R5, R5, CS_MASK
WRCSR GPIO_OUT, R5
HALT
