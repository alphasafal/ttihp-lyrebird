; Manchester (IEEE 802.3) transmitter: a 1 rises in the middle of the bit, a 0 falls.
;   out0 = line (idles low); PERIOD = half a bit - 1, at least 5; bytes go out LSB first
;   host: push the frame (e.g. preamble 0x55 0x55, start byte 0xD5, data); when the FIFO
;         runs dry the line returns low and the frame is over
idle:   pull  r0              ; wait for the first byte
byte:   not   r3, r0
        ldi   r1, 8
bit:  @ sho   r3, lsb, 0      ; first half: the complement of the bit
      @ sho   r0, lsb, 0      ; second half: the bit itself
        djnz  r1, bit
        pull  r0, nb          ; next byte, if there is one
        jc    byte
      @ clr   0               ; no more data: the line returns low
        jmp   idle
