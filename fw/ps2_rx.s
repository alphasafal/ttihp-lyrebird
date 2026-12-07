; PS/2 receiver (keyboard or mouse to host).
;   in0 = CLK, in1 = DATA (both pulled up; the device drives them)
;   host: pop scan codes. Frames with a bad start, parity or stop bit are dropped.
frame:  wait  in0.hi
        wait  in0.lo          ; falling clock: start bit
        tst   1
        jc    frame           ; start bit must be 0
        ldi   r0, 0
        ldi   r2, 0           ; number of 1 bits
        ldi   r1, 9           ; 8 data bits, LSB first, then odd parity
bit:    wait  in0.hi
        wait  in0.lo
        shi   r0, lsb, 1, w16
        jnc   zero
        addi  r2, 1
zero:   djnz  r1, bit
        shr   r2              ; C = parity of data + parity bit, must be odd
        jnc   frame
        wait  in0.hi
        wait  in0.lo
        tst   1
        jnc   frame           ; stop bit must be 1
        shl   r0              ; data sits in r0[14:7], parity in r0[15]
        swap  r0              ; -> data in r0[7:0]
        push  r0
        jmp   frame
