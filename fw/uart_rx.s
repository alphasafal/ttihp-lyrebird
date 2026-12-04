; UART receiver, 8N1.
;   in0 = RX
;   PERIOD = clk / baud - 1
;   host: pop received bytes from the RX FIFO (a frame with a bad stop bit is dropped)
start:  wait  in0.fall        ; start-bit edge
        thalf                 ; re-phase the bit clock: next tick is mid start bit
      @ jhi   in0, start      ; line already high again: it was a glitch
        ldi   r1, 8
bit:  @ shi   r0, lsb, 0      ; sample mid-bit, LSB first
        djnz  r1, bit
      @ jlo   in0, start      ; stop bit must be high
        push  r0
        jmp   start
