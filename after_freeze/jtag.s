; jtag.s - JTAG controller (flex audit).  out slot 0 = TCK, 1 = TMS, 2 = TDI; in0 = TDO.
;   Host pushes: number of bits (1..8), TMS bits, TDI bits (low bit first).  Reply: TDO bits.
;   TCK = clk / (2 * (PERIOD + 1)).
jt:     dirm 0b0111, 0b0111
ji:     pull r2
        pull r1
        pull r0
jb:   @ sho  r1, lsb, 1, clr 0       ; TMS out, TCK low
        sho  r0, lsb, 2              ; TDI out
      @ shi  r3, lsb, 0, set 0       ; TCK high, sample TDO
        djnz r2, jb
      @ clr  0
        push r3
        jmp  ji
