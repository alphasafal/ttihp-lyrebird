; CAN receiver with acknowledge (classic CAN, 11-bit and 29-bit identifiers) on three engines.
; The same image goes into all three; each starts at its own entry:
;
;   bitl:  follows the bus. Finds the start of a frame, keeps the bit clock on the edges
;          towards dominant, samples every bit, removes the stuff bits, hands each bit on.
;   crc:   runs the CRC-15 over the bits of the frame.
;   frm:   puts the fields together; a frame whose CRC is right is acknowledged on the bus and
;          then given to the host, whole. Anything else is counted and dropped.
;
;   flags: 0 = the bit just received          1 = pulses once per bit (after flag 0 is right)
;          2 = inside the stuffed part of a frame: set by bitl at the start bit, cleared by
;              frm after the last CRC bit, or by bitl when the frame breaks off
;          4 = the CRC of everything so far in this frame leaves no remainder
;
;   bitl:  in0 = the bus (1 = recessive), in2 = flag 2.   PERIOD = clocks per bit - 3
;   crc:   in0 = flag 0, in1 = flag 1, in2 = flag 2.
;   frm:   in0 = flag 0, in1 = flag 1, in2 = flag 2, in3 = flag 4; output 0 = the bus (open
;          drain).                                        PERIOD = clocks per bit - 1
;
;   The image starts with the three entries and the two numbers that set the bit rate, so
;   that one image serves every rate: the host writes words 3 and 4 before it starts the
;   engines. For n clocks per bit and a sample point s clocks into the bit:
;     word 3 = s - 5,  word 4 = n - s - 14,  bitl's PERIOD = n - 3,  frm's PERIOD = n - 1.
;   As assembled: 80 clocks per bit (500 kbit/s at 40 MHz), sampled at 70%. The acknowledge
;   needs n - s >= 14; at 40 clocks per bit (1 Mbit/s) that means sampling at 60%.
;
;   host:  frm pushes one record per good frame: a byte with bit 7 = 29-bit identifier,
;          bit 6 = remote frame, bits 3..0 = length code; the identifier as four bytes, high
;          byte first; then the data bytes (none in a remote frame, 8 for any length code
;          above 8). If the host does not read, frm waits, and frames that arrive meanwhile
;          are neither stored nor acknowledged. Words 5 and 6 of frm's memory count what was
;          dropped, and the host can read them: nbad (CRC wrong, or the bit after the CRC
;          dominant) and ncut (a frame that broke off: six equal bits, or a start bit that
;          did not last).
;
;   Not done: error frames and overload frames are not sent (a frame with an error is simply
;   not acknowledged), and nothing is transmitted except the acknowledge bit. The bit clock
;   moves all the way to every edge towards dominant that lasts three clocks or more: there
;   is no limit on the jump (CAN's SJW), so a longer dominant pulse inside a recessive bit
;   can cost the frame; shorter ones are ignored. A frame goes
;   to the host once it is acknowledged; an error in the seven bits that end the frame does
;   not take it back, so a frame its sender repeats for that reason arrives twice. With a
;   transceiver, output 0 goes to its TXD as a push-pull pin and in0 of bitl comes from RXD.
        jmp   bitl                   ; word 0
        jmp   crc                    ; word 1
        jmp   frm                    ; word 2
sp:     .word 51                     ; word 3
ad:     .word 10                     ; word 4
nbad:   .word 0                      ; word 5
ncut:   .word 0                      ; word 6

; ---------------------------------------------------------------- bitl: the bits
bitl:   ldi   r1, sp
        ldm   r1, [r1]               ; r1 = clocks from an edge to the sample point
integ:  clrf  2
        ldi   r3, 11                 ; the bus is free after 11 recessive bits
i1:     wait  tick.hi
        nop
      @ tst   0
        jnc   integ
        djnz  r3, i1
idle:   wait  in0.lo                 ; a start of frame: its edge sets the bit clock. (The level, not
        setf  2                      ; the edge: one that came while the last sample was handed on counts.)
        nop
        jhi   in0, glitch            ; over within three clocks: a spike, not an edge
        tld   r1
      @ tst   0
        jc    glitch                 ; it did not last: not a start of frame
        ldi   r2, 4                  ; four more dominant bits and a stuff bit must follow
        call  pub
; ---- the bus was dominant at the last sample point. No edge to wait for: CAN moves the bit
;      clock only on edges towards dominant.
dom:    wait  tick.hi
        nop
      @ tst   0
        jlo   in2, tail              ; the stuffed part is over: this is the bit after the CRC
        jc    d2r
        call  pub
        djnz  r2, dom
        wait  tick.hi                ; five dominant bits: a recessive stuff bit comes now
        nop
      @ tst   0
        jnc   integ                  ; a sixth: the frame is broken off
        ldi   r2, 4
        jmp   rec
d2r:    ldi   r2, 4
        call  pub
; ---- the bus was recessive at the last sample point
rec:    wait  in0.fall, tick.hi      ; an edge towards dominant moves the bit clock,
        jc    rs
        nop
        jhi   in0, rec               ; unless the bus is recessive again three clocks later: a spike
        tld   r1
rs:   @ tst   0
        jlo   in2, tail
        jnc   r2d
        call  pub
        djnz  r2, rec
rst:    wait  in0.fall, tick.hi      ; five recessive bits: the dominant stuff bit brings an edge
        jc    rs2
        nop
        jhi   in0, rst
        tld   r1
rs2:  @ tst   0
        jc    integ                  ; six recessive bits
        ldi   r2, 4
        jmp   dom
r2d:    ldi   r2, 4
        call  pub
        jmp   dom
; ---- after the CRC nothing is stuffed: its delimiter goes on to frm, the acknowledge slot
;      and its delimiter go by, and seven recessive bits end the frame
tail:   call  pub
        ldi   r3, 2
t1:     wait  in0.fall, tick.hi
        jc    t2
        nop
        jhi   in0, t1
        tld   r1
t2:   @ tst   0
        djnz  r3, t1
        ldi   r3, 7
        jmp   i1
glitch: clrf  2                      ; the bus is still free
        jmp   idle
; ---- hand a bit on: flag 0 = C, then a pulse on flag 1
pub:    jc    p1
        clrf  0
        jmp   p2
p1:     setf  0
p2:     setf  1
        clrf  1
        ret

; ---------------------------------------------------------------- crc: the check
; CRC-15 (x^15 + x^14 + x^10 + x^8 + x^7 + x^4 + x^3 + 1) with the register mirrored, so that
; the right-shifting lfsr step computes it. All bits from the start bit to the last CRC bit
; leave no remainder in a good frame.
crc:    ldw   r1, 0x4CD1
c0:     wait  in2.rise               ; a frame starts
        ldi   r3, 0
        clrf  4
c1:     wait  in1.rise, in2.lo       ; a bit, or the end of the stuffed part
        jc    c0
        tst   0
        lfsr  r3, r1
        jz    r3, c2
        clrf  4
        jmp   c1
c2:     setf  4
        jmp   c1

; ---------------------------------------------------------------- frm: the frame
frm:    set   0                      ; the bus is released
        drv   0
f0:     wait  in2.rise               ; a frame starts
f1:     ldi   r0, 0
        ldi   r1, 12                 ; the start bit and 11 bits of identifier
        call  bits
        mov   r3, r0
        ldi   r0, 0
        ldi   r1, 2                  ; RTR (or SRR) and IDE
        call  bits
        ldi   r2, bid
        ldi   r1, 1
        and   r1, r0
        jnz   r1, ext
        stm   r1, [r2]+              ; 11-bit identifier: the high word is 0
        stm   r3, [r2]+
        ldi   r1, 5                  ; r0 and the length code
        jmp   ctl
ext:    mov   r0, r3
        ldi   r1, 2
        call  bits                   ; 13 bits of the identifier ...
        stm   r0, [r2]+
        ldi   r1, 16
        call  bits                   ; ... and its other 16
        stm   r0, [r2]+
        ldi   r0, 1                  ; (ends up in bit 7: a 29-bit identifier)
        ldi   r1, 7                  ; RTR, r1, r0 and the length code
ctl:    call  bits
        ldi   r1, 0xCF
        and   r0, r1
        ldi   r1, buf
        stm   r0, [r1]
        ldi   r3, 15
        and   r3, r0                 ; the number of data bytes ...
        ldi   r1, 8
        cmplt r1, r3
        jnc   f2
        ldi   r3, 8                  ; ... is 8 for any length code above 8 ...
f2:     ldi   r1, 0x40
        and   r1, r0
        jz    r1, f3
        ldi   r3, 0                  ; ... and none in a remote frame
f3:     jz    r3, f5
f4:     ldi   r1, 8
        call  bits
        stm   r0, [r2]+
        djnz  r3, f4
f5:     ldi   r1, 15                 ; the CRC
        call  bits
        clrf  2                      ; the stuffed part ends here
        ldi   r0, ad
        ldm   r0, [r0]
        wait  in1.rise, in2.hi       ; the bit after the CRC (or, if that never came, a new frame)
        jc    lost
        jlo   in0, bad               ; it has to be recessive,
        jlo   in3, bad               ; and the CRC right: only then
        tld   r0
      @ clr   0                      ; the acknowledge: one dominant bit
      @ set   0
        mov   r3, r2                 ; the frame in memory ends here
        ldi   r2, buf
        ldm   r0, [r2]+
        push  r0                     ; kind and length code
        ldi   r1, 2
h1:     ldm   r0, [r2]+              ; the identifier: two words, four bytes
        swap  r0
        push  r0
        swap  r0
        push  r0
        djnz  r1, h1
h2:     cmp   r2, r3
        jc    f0
        ldm   r0, [r2]+
        push  r0
        jmp   h2
; ---- the next r1 bits into r0, the first one highest
bits:   wait  in1.rise, in2.lo
        jc    cut
        shi   r0, msb, 0
        djnz  r1, bits
        ret
bad:    ldi   r1, nbad
        call  count
        jmp   f0
cut:    ldi   r1, ncut               ; the frame broke off
        call  count
        jmp   f0
lost:   ldi   r1, ncut               ; it broke off in the last stuff bit, and the next one is here
        call  count
        jmp   f1
count:  ldm   r0, [r1]
        addi  r0, 1
        stm   r0, [r1]
        ret
buf:    .word 0                      ; kind and length code
bid:    .word 0                      ; identifier, high word
        .word 0                      ; identifier, low word
        .word 0                      ; up to eight data bytes, one per word
        .word 0
        .word 0
        .word 0
        .word 0
        .word 0
        .word 0
        .word 0
