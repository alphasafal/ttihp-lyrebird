; SPI controller, CPHA = 1 (modes 1 and 3), 8-bit, MSB first.
;   out0 = MOSI, out1 = SCK, out2 = CSn, in0 = MISO
;   SCK = clk / (2 * (PERIOD + 1))
;   CPOL is the reset level of out1: OINIT = 0b0100 for mode 1, 0b0110 for mode 3
;   host: push N then N bytes; pop N bytes
;   MISO is sampled on the trailing edge, so the path SCK pad -> peripheral -> MISO pad may
;   take up to PERIOD - 1 clocks
        dirm  7, 7            ; drive MOSI, SCK and CSn
frame:  pull  r2              ; N = bytes in this frame
      @ clr   2               ; CSn low
byte:   pull  r0
        ldi   r1, 8
bit:  @ sho   r0, msb, 0, ns, tgl 1   ; leading edge: present the bit
      @ shi   r0, msb, 0, tgl 1       ; trailing edge: sample MISO
        djnz  r1, bit
        push  r0
        djnz  r2, byte
      @ set   2               ; CSn high
        jmp   frame
