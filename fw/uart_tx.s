; UART transmitter, 8N1.
;   out0 = TX (set OINIT bit 0 so the line idles high)
;   PERIOD = clk / baud - 1
;   host: push bytes into the TX FIFO
        drv   0               ; only matters when TX is mapped to a bidirectional pin
loop:   pull  r0              ; wait for a byte
      @ clr   0               ; start bit
        ldi   r1, 8
bit:  @ sho   r0, lsb, 0      ; one data bit per tick, LSB first
        djnz  r1, bit
      @ set   0               ; stop bit
        jmp   loop
