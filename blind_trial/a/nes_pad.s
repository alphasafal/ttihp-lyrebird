; NES controller: a 4021 shift register. in0 = LATCH, in1 = CLK, output slot 0 = DATA.
; Host pushes a byte, 1 = pressed: bit 0 A, 1 B, 2 Select, 3 Start, 4 Up, 5 Down, 6 Left, 7 Right.
; The newest byte counts from the next LATCH on. Pressed reads low; after eight clocks DATA stays low.
; No @ and no PERIOD: the console owns the time. Reset level of slot 0: high.
        set   0
        drv   0
        ldi   r1, 0xFF          ; nothing pressed (kept inverted, high byte 0)
shift:  wait  in0.rise, in1.rise
        jnc   latch             ; LATCH, also when both rise together
        sho   r2, lsb, 0        ; CLK: next button; zeros follow the eighth
        jlo   in0, shift
latch:  pull  r0, nb            ; take the newest byte the host has pushed
        jnc   load
        not   r1, r0
        ldih  r1, 0
        jmp   latch
load:   mov   r2, r1
        sho   r2, lsb, 0        ; A is on DATA while LATCH is still high
        jhi   in0, latch        ; transparent while LATCH is high, as the 4021 is
        jmp   shift
