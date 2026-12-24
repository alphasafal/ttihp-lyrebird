; NEC infrared remote control, demodulated signal (low = burst) on output slot 0.
; One tick is one NEC unit of 562.5 us: PERIOD = 22499 at 40 MHz. Reset level of slot 0: high.
; Host pushes: address, command [, repeat flag]. The flag is looked at in the final burst.
; Frame start to repeat code, and any start to the next frame, is 192 units = 108 ms.
        set   0
        drv   0
frame:  pull  r0                ; address
        pull  r1                ; command
        ldw   r3, 0xFF00
        swap  r2, r0            ; address, 0
        or    r0, r2            ; address, address
        xor   r0, r3            ; inverted address, address: goes out lsb first
        swap  r2, r1
        or    r1, r2
        xor   r1, r3
      @ clr   0                 ; unit 0: leader, 16 low
        ldi   r3, 15
        call  idle
      @ set   0                 ; unit 16: 8 high
        ldi   r3, 7
        call  idle
        mov   r2, r0
        call  send
        mov   r2, r1
        call  send              ; 32 bits, always 96 units
      @ clr   0                 ; unit 120: final burst
        ldi   r0, 0
        pull  r0, nb            ; r0 stays 0 if the host sent nothing
      @ set   0                 ; unit 121
        ldi   r3, 70
        call  idle
        jz    r0, frame         ; the next @ is unit 192 or later
      @ clr   0                 ; unit 192: repeat code, 16 low
        ldi   r3, 15
        call  idle
      @ set   0                 ; 4 high
        ldi   r3, 3
        call  idle
      @ clr   0                 ; burst
      @ set   0                 ; unit 192 + 21
        ldi   r3, 170
        call  idle
        jmp   frame

idle: @ nop                     ; r3 units
        djnz  r3, idle
        ret

send:   ldi   r3, 16            ; 16 bits of r2, lsb first: 0 = 1 low 1 high, 1 = 1 low 3 high
bit:  @ clr   0
        shr   r2                ; C = the bit
      @ set   0
        jnc   next
      @ nop
      @ nop
next:   djnz  r3, bit
        ret
