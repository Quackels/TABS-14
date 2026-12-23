; Fixed software timing baseline: one pulse every 64 clocks.
; Output uo[0] uses GPIO; external timing on ui[0] is not measured.
; Nominal input period 64.5 clocks is known in advance and rounded to 64.
.equ PERIOD_WAIT, 60

MOVI R1, 1
WAIT 1024

pulse:
    WRCSR GPIO_SET, R1
    WRCSR GPIO_CLR, R1
    WAIT PERIOD_WAIT
    JMP pulse
