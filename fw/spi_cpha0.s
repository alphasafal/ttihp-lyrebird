; SPI controller, CPHA = 0 (modes 0 and 2), 8-bit, MSB first.
;   out0 = MOSI, out1 = SCK, out2 = CSn, in0 = MISO
;   SCK = clk / (2 * (PERIOD + 1))
;   CPOL is the reset level of out1: OINIT = 0b0100 for mode 0, 0b0110 for mode 2
;   host: push N then N bytes; pop N bytes
;   MISO is sampled one clock after the leading edge, so the path SCK pad -> peripheral ->
;   MISO pad may take up to PERIOD clocks
        dirm  7, 7            ; drive MOSI, SCK and CSn
frame:  pull  r2              ; N = bytes in this frame
      @ clr   2               ; CSn low
byte:   pull  r0
        ldi   r1, 8
      @ sho   r0, msb, 0, ns  ; present the MSB half a clock before the first edge
bit:  @ tgl   1                       ; leading edge
        shi   r0, msb, 0              ; sample MISO one clock later
      @ sho   r0, msb, 0, ns, tgl 1   ; trailing edge: present the next bit
        djnz  r1, bit
        push  r0
        djnz  r2, byte
      @ set   2               ; CSn high
        jmp   frame
