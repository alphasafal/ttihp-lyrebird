; Byte receiver. Idle high on both lines. A falling edge on in0 means 0,
; on in1 means 1. The sender delivers each byte MSB first, eight pulses.
frame: ldi r1, 8
bit:   shl r0
       wait in0.fall, in1.fall
       jnc zero
       addi r0, 1
zero:  djnz r1, bit
       push r0
       jmp frame
