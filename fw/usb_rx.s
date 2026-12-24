; Low-speed USB device, part 1 of 4: the receiver (engine 0).
;
; Follows the bus, recovers the bit clock from its edges, undoes NRZI and bit stuffing and
; pushes the bytes of every packet (PID first, CRC included). The next engine (usb_dev.s)
; takes them. For a 40 MHz clock: PERIOD = 23, FRAC = 171 (a bit is 26.67 clocks).
;
;   in0 = D-, in1 = D+, in2 = flag 5
;   flags: 0 = the bit just decoded     1 = toggles once per bit (and once more at the end)
;          2 = between SYNC and the end of the packet (0 and 1 feed usb_crc.s)
;          3 = set when a packet has ended, or with flag 7
;          5 = our own transmitter is on the bus (set by usb_tx.s): not a packet for us
;          7 = set after 3 us of SE0: a bus reset
;   r0 = the byte being put together            r1 = clocks from an edge to the sample point
;   r2 = ones left before a stuffed bit         r3 = bits left in the byte
;
; The state of the line (J or K) is where the program is: nJ..zJ run while it is J, nK..zK
; while it is K. An edge that comes early is still seen, because each wait looks at the
; level the line will have after the edge.
rx:     ldi   r1, 8
idle:   wait  in0.lo                 ; D- goes low: a packet starts (K), or SE0
        jhi   in2, mine
        ldi   r2, 10                 ; if this is K, D+ goes high too: the two edges need not come
        tld   r2                     ; together (slow edges, two pads, two synchronisers), so it
        wait  in1.hi, tick.hi        ; has 10 clocks more (250 ns)
        jc    se0
hunt:   tld   r1                     ; SYNC: follow its edges ...
      @ nop                          ; (the middle of the bit)
        jhi   in1, hk
        wait  in0.lo, tick.hi        ; from J the next edge takes D- low
        jmp   h2
hk:     wait  in1.lo, tick.hi        ; from K it takes D+ low
h2:     jnc   hunt                   ; an edge: SYNC goes on
      @ nop                          ; no edge for a whole bit: the K K that ends SYNC
        setf  2
        ldi   r2, 5                  ; that 1 counts towards stuffing
        ldi   r3, 8
; ---- the line is K
nK:     wait  in1.lo, tick.hi        ; an edge takes D+ low
        jc    sK
        tld   r1                     ; an edge: the sample point follows it by half a bit
sK:   @ shi   r0, lsb, 1             ; D+ still high: no edge, a 1
        jnc   zK
        setf  0
        call  bit
        djnz  r2, nK
        wait  in1.lo, tick.hi        ; six ones: the next bit is a stuffed 0, always an edge
        jc    uK
        tld   r1
uK:   @ nop                          ; its sample point; the bit is dropped
        ldi   r2, 6
        jmp   nJ
zK:     jlo   in0, eop               ; both lines low: the end of the packet
        clrf  0
        ldi   r2, 6
        call  bit
; ---- the line is J
nJ:     wait  in0.lo, tick.hi        ; an edge takes D- low
        jc    sJ
        tld   r1
sJ:   @ shi   r0, lsb, 0             ; D- still high: a 1
        jnc   zJ
        setf  0
        call  bit
        djnz  r2, nJ
        wait  in0.lo, tick.hi
        jc    uJ
        tld   r1
uJ:   @ nop
        ldi   r2, 6
        jmp   nK
zJ:     jlo   in1, eop
        clrf  0
        ldi   r2, 6
        call  bit
        jmp   nK
bit:    tglf  1                      ; one more bit: tell the CRC engine, count it,
        djnz  r3, b1
        push  r0, nb                 ; and pass on a complete byte
        ldi   r3, 8
b1:     ret
eop:    clrf  2
        tglf  1                      ; lets the CRC engine finish
        setf  3                      ; tells the device logic
        wait  in0.hi                 ; SE0 is over
        jmp   idle
se0:    ldi   r2, 120                ; SE0 with no packet before it: a keep-alive, or a reset
        tld   r2
        wait  in0.hi, tick.hi
        jnc   idle                   ; over within 3 us: nothing to do
        setf  7                      ; a bus reset
        setf  3
        wait  in0.hi
        jmp   idle
mine:   wait  in2.lo                 ; our transmitter is done
        jmp   idle
