; Train the ATU on rising edges of ui[0].
; ATU_MODE=1 freezes the learned fractional period; 5 adapts continuously.
; Both modes use the same training and execute the same independent work.
; uo[7] is the ATU event output; uo[6:0] is a workload completion result.
.equ ATU_MODE, 5

MOVI R1, 0x10
WRCSR ATU_EDGE_CFG, R1

train:
    RDCSR R2, ATU_PERIOD_STATUS
    ANDI R2, R2, 1
    BR EQ, train

; Allow additional samples to settle before starting either mode.
WAIT 1024
MOVI R1, ATU_MODE
WRCSR ATU_FRAC_CMD, R1

; Independent CPU workload while the ATU produces timing events.
MOVI R2, 0
MOVI R3, 127

work:
    ADDI R2, R2, 1
    SUBI R3, R3, 1
    BR NE, work

WRCSR GPIO_OUT, R2
HALT
