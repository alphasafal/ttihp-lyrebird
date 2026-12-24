; MDIO controller (IEEE 802.3 clause 22).
;   out0 = MDIO (push-pull, released between frames), out1 = MDC, in0 = MDIO
;   PERIOD = half an MDC period minus one: 7 at 40 MHz is 2.5 MHz
;   host pushes  PHY address (bit 7 set = read), register address, and for a write data high, data low
;   host reads, after a read only:  data high, data low, status (0 = a PHY pulled the turnaround low)
        clr   1
        drv   1
loop:   pull  r0              ; read flag, PHY address
        pull  r3              ; register address
        shl   r3
        shl   r3
        swap  r0
        shl   r0              ; C = read flag, address in bits 13:9
        jc    rd
        shr   r0
        shr   r0
        or    r0, r3
        ldw   r2, 0x5002      ; 01 01 ..... ..... 10
        or    r0, r2
        pull  r1
        swap  r1
        pull  r3
        or    r1, r3
        ldi   r3, 0           ; r3 = 1 for a read
        jmp   pre
rd:     shr   r0
        shr   r0
        or    r0, r3
        ldw   r2, 0x6000      ; 01 10 ..... ..... and the turnaround, which is not sent
        or    r0, r2
        ldi   r3, 1

pre:    set   0
        drv   0
        ldi   r2, 32
p:    @ clr   1
      @ set   1               ; the PHY samples on the rising edge
        djnz  r2, p
        ldi   r2, 16
        sub   r2, r3
        sub   r2, r3          ; a read sends 14 bits, a write 16
h:    @ sho   r0, msb, 0, w16, clr 1
      @ set   1
        djnz  r2, h
        ldi   r2, 16
        jnz   r3, ta
d:    @ sho   r1, msb, 0, w16, clr 1
      @ set   1
        djnz  r2, d
      @ clr   1
        rel   0
        jmp   loop

ta:   @ clr   1
        rel   0               ; turnaround, first bit: nobody drives
      @ set   1
      @ clr   1
      @ shi   r1, msb, 0, ns, set 1   ; second bit: the PHY drives 0
        ldi   r3, 0
        jnc   r
        ldi   r3, 1
r:    @ clr   1
      @ shi   r1, msb, 0, w16, set 1  ; sample on the rising edge: the PHY changes after it
        djnz  r2, r
      @ clr   1
        swap  r1
        push  r1
        swap  r1
        push  r1
        push  r3
        jmp   loop
