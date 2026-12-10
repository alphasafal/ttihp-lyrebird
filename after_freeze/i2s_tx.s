; i2s_tx.s - I2S transmitter, 16-bit stereo, Philips format (flex audit)
;   out slot 0 = BCLK, 1 = WS (low = left), 2 = SD.  BCLK = clk / (2 * (PERIOD + 1)).
;   Host pushes high byte then low byte of every sample, left first.
i2s:    dirm 0b0111, 0b0111
wd:     pull r0
        swap r0
        pull r1
        or   r0, r1
        ldi  r2, 15
bt:   @ sho  r0, msb, 2, w16, clr 0  ; data changes on the falling edge of BCLK
      @ set  0
        djnz r2, bt
      @ sho  r0, msb, 2, w16, clr 0  ; last bit of the word
        tgl  1                       ; WS changes one bit early
      @ set  0
        jmp  wd
