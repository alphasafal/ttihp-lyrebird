; 1-Wire controller (Dallas/Maxim), standard speed.
;   out0/in0 = DQ, open drain: OD = 0b0001, OINIT = 0b0001; 4.7 kOhm pull-up on the pin
;   PERIOD = 1 us - 1   (33 MHz: 32)
;   host: push 0     -> pop 0 if a device answered the reset pulse, 1 if none did
;         push 1, b  -> write byte b LSB first, pop the byte read back in the same slots
;                       (to read a byte, write 0xFF)
cmd:    pull  r3
        jnz   r3, touch
      @ clr   0               ; reset pulse: 480 us low
        ldw   r1, 479
rl:   @ djnz  r1, rl
      @ set   0               ; release
        ldi   r2, 0
        ldi   r1, 69
pw:   @ djnz  r1, pw
      @ shi   r2, msb, 0      ; 70 us after release: 0 = presence pulse
        ldw   r1, 410
rr:   @ djnz  r1, rr          ; rest of the 480 us presence window
        push  r2
        jmp   cmd
touch:  pull  r0
        ldi   r1, 8
        ldi   r3, 0
slot: @ clr   0               ; t = 0: start of the time slot
        ldi   r2, 5
w1:   @ djnz  r2, w1          ; t = 1..5
      @ sho   r0, lsb, 0      ; t = 6: a 1 releases the line, a 0 keeps it low
        ldi   r2, 8
w2:   @ djnz  r2, w2          ; t = 7..14
      @ shi   r3, lsb, 0      ; t = 15: sample, LSB first
        ldi   r2, 44
w3:   @ djnz  r2, w3          ; t = 16..59
      @ set   0               ; t = 60: release
      @ nop                   ; recovery
      @ nop
        djnz  r1, slot
        push  r3
        jmp   cmd
