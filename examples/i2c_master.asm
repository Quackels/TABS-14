; TABS-14 software I2C master: one 7-bit-address write transaction.
; uio[0] = SCL, uio[1] = SDA (external pull-ups required).
; Drive low using GPIO_OE_SET; release using GPIO_OE_CLR.
; Never drive either bus pin high. uo[0] = ACK success, uo[1] = NACK.
; Assumes a single master and a slave that eventually releases SCL.
.equ ADDRESS_BYTE, 0xA0
.equ DATA_BYTE, 0xA5
.equ SCL_OE, 1
.equ SDA_OE, 2
.equ SCL_IN, 0x20
.equ SDA_IN, 0x40
.equ BUS_IN, 0x60
.equ HALF_WAIT, 250
.equ ACK_WAIT, 125

; Output latch remains zero for both bus pins.
MOVI R0, 0
WRCSR GPIO_OUT, R0
WRCSR GPIO_OE, R0
MOVI R1, SCL_OE
MOVI R2, SDA_OE
MOVI R3, ADDRESS_BYTE
MOVI R6, DATA_BYTE
MOVI R7, 2
MOVI R4, 8

; Wait for both wires to be released before issuing START.
wait_idle:
    RDCSR R5, GPIO_IN
    ANDI R5, R5, BUS_IN
    CMPI R5, BUS_IN
    BR NE, wait_idle

WAIT HALF_WAIT
WRCSR GPIO_OE_SET, R2
WAIT HALF_WAIT
WRCSR GPIO_OE_SET, R1

send_bit:
    ; Set SDA while SCL is low, MSB first.
    ANDI R5, R3, 0x80
    BR EQ, zero_bit
    WRCSR GPIO_OE_CLR, R2
    JMP bit_ready

zero_bit:
    WRCSR GPIO_OE_SET, R2
    NOP

bit_ready:
    WAIT HALF_WAIT
    WRCSR GPIO_OE_CLR, R1

wait_bit_high:
    ; Observe the actual SCL pin, not just the master's OE.
    RDCSR R5, GPIO_IN
    ANDI R5, R5, SCL_IN
    BR EQ, wait_bit_high

    WAIT HALF_WAIT
    WRCSR GPIO_OE_SET, R1
    SHL R3, R3
    SUBI R4, R4, 1
    BR NE, send_bit

; Ninth clock: release SDA so the slave can ACK.
WRCSR GPIO_OE_CLR, R2
WAIT HALF_WAIT
WRCSR GPIO_OE_CLR, R1

wait_ack_high:
    RDCSR R5, GPIO_IN
    ANDI R5, R5, SCL_IN
    BR EQ, wait_ack_high

WAIT ACK_WAIT
RDCSR R5, GPIO_IN
ANDI R5, R5, SDA_IN
WAIT ACK_WAIT
WRCSR GPIO_OE_SET, R1
BR NE, nack

; Send the payload only if the address was acknowledged.
SUBI R7, R7, 1
BR EQ, success
MOV R3, R6
MOVI R4, 8
JMP send_bit

success:
    MOVI R0, 1
    JMP stop

nack:
    MOVI R0, 2

stop:
    ; SDA low during the low phase, then wait for actual SCL high.
    WRCSR GPIO_OE_SET, R2
    WAIT HALF_WAIT
    WRCSR GPIO_OE_CLR, R1

wait_stop_high:
    RDCSR R5, GPIO_IN
    ANDI R5, R5, SCL_IN
    BR EQ, wait_stop_high

WAIT HALF_WAIT
WRCSR GPIO_OE_CLR, R2

; Publish status; bus remains released. Halt after this transaction.
WRCSR GPIO_OUT, R0
HALT
