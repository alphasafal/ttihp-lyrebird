; Manchester (IEEE 802.3) receiver with clock recovery in firmware: the bit clock is
; re-phased on every mid-bit edge. Tested with the transmitter's clock 10% fast to 30% slow
; (PERIOD 7); a slower bit rate tolerates more.
;   in0 = line; PERIOD = a quarter bit - 1, at least 7. Push the same value once at start.
;   A frame is preamble bits 1010... (0x55 bytes), then the start byte 0xD5, then data. It
;   ends when the line stops changing.
;   host: push PERIOD & 255 once; pop the data bytes
        pull  r3              ; a quarter bit - 1
frame:  ldi   r0, 0
        ldi   r1, 0           ; 0: still looking for the start byte
        tst   0
        jc    w1
        wait  in0.hi          ; the first edge (in the preamble every edge is mid-bit)
        jmp   got
w1:     wait  in0.lo
got:    tld   r3              ; re-phase the bit clock on this mid-bit edge
        shi   r0, lsb, 0      ; the bit is the level after the edge: rising = 1
        jz    r1, hunt
        djnz  r1, next
        push  r0              ; a whole byte
        ldi   r1, 8
        jmp   next
hunt:   cmpi  r0, 0xD5        ; the start byte?
        jnc   next
        ldi   r1, 8
next: @ nop                   ; a quarter bit after the edge
      @ nop                   ; half: the bit boundary, where the line may change
      @ tst   0               ; three quarters: C = level in the first half of the next bit
        jc    x1
        wait  in0.hi, tick.hi ; the next mid-bit edge is due a quarter bit from now
        jnc   got
        tld   r3
        wait  in0.hi, tick.hi ; allow it to be up to a quarter bit late
        jnc   got
        jmp   frame           ; no edge: the frame is over
x1:     wait  in0.lo, tick.hi
        jnc   got
        tld   r3
        wait  in0.lo, tick.hi
        jnc   got
        jmp   frame
