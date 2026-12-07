; SPI target (peripheral), mode 0, MSB first, 8-bit.
;   in0 = SCK, in1 = MOSI, in2 = CSn, out0 = MISO (driven only while selected)
;   SCK half period at least 8 clocks (33 MHz: SCK up to 2 MHz)
;   host: push reply bytes ahead of time (0xFF is sent when there is none);
;         pop the bytes received
idle:   rel   0               ; not selected: let go of MISO
        wait  in2.lo          ; selected
        drv   0
        ldi   r0, 0xFF
next:   pull  r0, nb          ; next reply byte, if the host gave one
        ldi   r1, 8
out:    sho   r0, msb, 0, ns  ; MISO = r0[7]
        wait  in0.lo, in2.hi  ; SCK low (C = 0) or deselected (C = 1)
        jc    idle
        wait  in0.hi, in2.hi  ; SCK rises
        jc    idle
        shi   r0, msb, 1      ; MOSI into r0[0]; the next reply bit moves up to r0[7]
        djnz  r1, out         ; and goes out at once: the controller has sampled
        push  r0, nb          ; byte complete (dropped if the host's FIFO is full)
        ldi   r0, 0xFF
        jmp   next
