; Mimic: hear a wire, then say it again, clock for clock. No protocol is known to it.
;   in0 = the wire to listen to, out0 = the pin to speak on (OINIT = the wire's idle level)
;   PERIOD = 0xFFFF
;   host: push n (1..255): the engine waits for n edges on in0 and writes the time of each,
;         counted from the edge before it, into its memory from `tape` on; flag 0 is set
;         when the last one is in. Push n again and it plays them on out0: the first edge at
;         once, each of the others as far behind the one before it as it was on the wire.
;         Between the two the tape is the host's: read it, change it, write another one.
;   A word of the tape is 65537 - (clocks between two edges). Edges may be 6 engine clocks
;   apart or more (the assembler prints that figure) and 65,535 at most. A shorter time is
;   not heard, and is said as 6; a longer one is recorded less 65,536; neither sets a flag.
;   With a prescaler everything is in engine clocks, so slower wires fit (PRESC 15: 0.4 us
;   to 26 ms at 40 MHz).
;   The first word (the time from the command to the first edge) is recorded and not played.
next:   pull  r2                     ; how many edges to hear
        ldi   r1, tape
        ldw   r0, 0xFFFF
        tld   r0
hear:   wait  in0.rise, in0.fall     ; any edge
        trd   r3                     ; what is left of 65535: the time since the edge before
        tld   r0
        stm   r3, [r1]+
        djnz  r2, hear
        setf  0                      ; heard
        pull  r2                     ; how many edges to say
        clrf  0
        ldi   r1, tape + 1
        drv   0
        ldi   r0, 0
        tld   r0                     ; the first edge at once
say:    ldm   r0, [r1]+              ; the time from the coming edge to the one after it
        not   r0
      @ tgl   0                      ; an edge, on its clock
        tld   r0                     ; one clock after the edge, whatever the memory took
        djnz  r2, say
        jmp   next
tape:   .word 0
