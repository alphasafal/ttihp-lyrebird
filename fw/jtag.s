; JTAG host: clocks TMS and TDI out and TDO in, up to eight bits per command.
;   outputs: 0 = TCK, 1 = TMS, 2 = TDI.  in0 = TDO.  TCK = clk / (2 * (PERIOD + 1)); PERIOD
;   at least 2, because TDO takes two clocks through the input synchroniser.
;   TMS changes as TCK falls and TDI one clock later; TDO is sampled as TCK rises.
;   host: three bytes per command: the number of bits (1 to 8), the TMS bits and the TDI bits,
;   first bit lowest. One byte comes back: the TDO bits, the first one in bit (8 - number),
;   zeros below it. TCK rests low between commands.
;   Walking the TAP states (reset, the scans) is the host's business: it is all in the TMS bits.
jtag:   dirm  0b0111, 0b0111
next:   pull  r2
        pull  r1
        pull  r0
        ldi   r3, 0
bit:  @ sho   r1, lsb, 1, clr 0      ; TMS out, TCK low
        sho   r0, lsb, 2             ; TDI out
      @ shi   r3, lsb, 0, set 0      ; TCK high: the target takes TMS and TDI, we take TDO
        djnz  r2, bit
      @ clr   0
        push  r3
        jmp   next
