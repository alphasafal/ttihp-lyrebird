; par8080.s - 8080-style 8-bit parallel write bus on three engines (flex audit)
;   E0 "lo": D0-D3 on its four output slots.  E1 "hi": D4-D7.  E2 "st": slot 0 = DC, slot 1 = WR.
;   The host pushes every byte to E0 and to E1 and a control byte (bit 0 = DC) to E2.
;   flags: 0 = low nibble valid, 1 = high nibble valid, 2 = strobe done.  in0 = flag 2 (E0, E1);
;   E2: in0 = flag 0, in1 = flag 1.
lo:     dirm 0b1111, 0b1111
lo1:    pull r0
        outr 0b1111, r0
        setf 0
        wait in0.rise
        clrf 0
        wait in0.fall
        jmp  lo1
hi:     dirm 0b1111, 0b1111
hi1:    pull r0
        shr  r0
        shr  r0
        shr  r0
        shr  r0
        outr 0b1111, r0
        setf 1
        wait in0.rise
        clrf 1
        wait in0.fall
        jmp  hi1
st:     dirm 0b0011, 0b0011
st1:    pull r0
        outr 0b0001, r0
        wait in0.hi
        wait in1.hi
        clr  1                       ; WR low
        nop
        set  1                       ; WR high: the display latches D0-D7
        setf 2
        wait in0.lo
        wait in1.lo
        clrf 2
        jmp  st1
