; WS2812 / NeoPixel LED strip driver.
;   out0 = DIN of the strip (idle low)
;   PERIOD = one third of a bit - 1   (33 MHz: 13 -> 0.42 us, so 0 = 0.42 us high,
;                                      1 = 0.85 us high, bit = 1.27 us: original WS2812B.
;   Newer parts (WS2812B-V5) want the 0 pulse under 0.38 us: PERIOD 10 -> 0.33 / 0.67 us,
;   and a latch pause over 280 us. Check the datasheet of the part on the strip.)
;   PERIOD >= 4 keeps the bit timing exact across bytes, as long as the host keeps the FIFO
;   from running empty (at 33 MHz one byte lasts 10 us; a FIFO write takes 4 us at SCK clk/8)
;   host: push G, R, B for each LED; stop pushing for 50 us (newer parts: 280 us) to latch
        drv   0
byte:   pull  r0
        ldi   r1, 8
bit:  @ set   0               ; every bit starts high
      @ sho   r0, msb, 0      ; second third: the data bit
      @ clr   0               ; last third: low
        djnz  r1, bit
        jmp   byte
