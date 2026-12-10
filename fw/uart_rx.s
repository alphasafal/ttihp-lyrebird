; UART receiver, 8N1.
;   in0 = RX
;   PERIOD = clk / baud - 1, at least 4 (5 clocks per bit)
;   host: pop received bytes from the RX FIFO. A frame with a bad stop bit is dropped. A byte
;         that finds the FIFO full is dropped too, and shared flag 7 is set (overrun).
; The start bit is found by level, not by edge, so a frame that follows the stop bit at once
; is not missed. A low stop bit (framing error or break) waits for the idle line first.
; Bits are sampled in the middle: the timer is loaded with half a bit minus the two clocks
; the start edge spends in the input synchroniser.
      @ nop                   ; the timer now holds PERIOD
        trd   r2
        shr   r2              ; half a bit
        addi  r2, -2          ; minus the synchroniser
bad:    wait  in0.hi          ; line idle (ignore a line held low)
start:  wait  in0.lo          ; start bit
        tld   r2              ; re-phase the bit clock: next tick is mid start bit
      @ jhi   in0, start      ; line already high again: it was a glitch
        ldi   r1, 8
bit:  @ shi   r0, lsb, 0      ; sample mid-bit, LSB first
        djnz  r1, bit
      @ jlo   in0, bad        ; stop bit must be high
        push  r0, nb          ; a full FIFO drops the byte; the receiver stays in step
        jc    start
        setf  7               ; overrun
        jmp   start
