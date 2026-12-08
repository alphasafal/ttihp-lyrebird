; SPI target (peripheral), mode 0, MSB first, 8-bit.
;   in0 = SCK, in1 = MOSI, in2 = CSn, out0 = MISO (driven only while selected)
;   SCK half period at least 8 clocks (33 MHz: SCK up to 2 MHz)
;   host: push reply bytes ahead of time (0xFF is sent when there is none);
;         pop the bytes received
; MISO changes only while SCK is low: the first bit as soon as the chip is selected, the
; others on the falling edge, so it is stable for the whole high phase.
idle:   rel   0               ; not selected: let go of MISO
        wait  in2.lo          ; selected
        ldi   r0, 0xFF
        pull  r0, nb          ; reply byte, if the host gave one
        sho   r0, msb, 0, ns  ; MISO = r0[7] ...
        drv   0               ; ... and drive it
        ldi   r1, 8
        jmp   high
next:   push  r0, nb          ; byte complete (dropped if the host's FIFO is full)
        ldi   r0, 0xFF
        pull  r0, nb          ; next reply byte
        ldi   r1, 8
low:    wait  in0.lo, in2.hi  ; SCK falls (C = 0) or deselected (C = 1)
        jc    idle
        sho   r0, msb, 0, ns  ; next MISO bit
high:   wait  in0.hi, in2.hi  ; SCK rises: the controller samples MISO
        jc    idle
        shi   r0, msb, 1      ; MOSI into r0[0]; the next reply bit moves up to r0[7]
        djnz  r1, low
        jmp   next
