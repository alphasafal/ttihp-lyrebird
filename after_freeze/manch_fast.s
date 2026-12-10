; manch_fast.s - Manchester at one half bit per tick, unrolled (flex audit)
mf:     drv  0
mi:     pull r2
        pull r0
top:  @ sho  r0, lsb, 0
        pull r1, nb
      @ tgl  0
        nop
      @ sho  r0, lsb, 0
        nop
      @ tgl  0
        nop
      @ sho  r0, lsb, 0
        nop
      @ tgl  0
        nop
      @ sho  r0, lsb, 0
        nop
      @ tgl  0
        nop
      @ sho  r0, lsb, 0
        nop
      @ tgl  0
        nop
      @ sho  r0, lsb, 0
        nop
      @ tgl  0
        nop
      @ sho  r0, lsb, 0
        nop
      @ tgl  0
        nop
      @ sho  r0, lsb, 0
        mov  r0, r1
      @ tgl  0
        djnz r2, top
      @ clr  0
        jmp  mi
