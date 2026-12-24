; USB Power Delivery: sends a GoodCRC message (BMC, 300 kbit/s) for every byte the host pushes.
;   out0 = CC (push-pull, released between messages), in0 = the same pin
;   PERIOD 65, FRAC 171: half a bit = 66.67 clocks at 40 MHz
;   host pushes the MessageID (0..7); header, CRC-32, 4b5b and BMC are done here
loop:   pull  r0
        ldi   r1, 7
        and   r0, r1
        swap  r0
        shl   r0              ; MessageID in bits 11:9
        ldi   r1, base
        ldm   r1, [r1]
        or    r0, r1
        ldi   r1, msg
        stm   r0, [r1]
; CRC-32, reflected, r1:r0. The 16 header bits are put in at once, then 16 steps
        not   r0              ; 0xFFFF ^ header
        ldw   r1, 0xFFFF
        ldi   r3, 16
crc:    shr   r1
        jc    c1
        shr   r0
        jmp   c2
c1:     shr   r0
        ldw   r2, 0x8000      ; ldi, ldih and or leave C alone
        or    r0, r2
c2:     jnc   c3
        ldw   r2, 0x8320
        xor   r0, r2
        ldw   r2, 0xEDB8
        xor   r1, r2
c3:     djnz  r3, crc
        not   r0
        not   r1
        ldi   r2, msg + 1
        stm   r0, [r2]+
        stm   r1, [r2]
; 4b5b: three words into twelve symbols
        ldi   r1, sym
        ldi   r3, msg
        ldm   r0, [r3]
        call  enc
        ldi   r3, msg + 1
        ldm   r0, [r3]
        call  enc
        ldi   r3, msg + 2
        ldm   r0, [r3]
        call  enc
; (nothing above is pinned: the timer has long run out when the frame starts)
; the frame. The first bit of the preamble is a 0 sent as a low level
      @ drv   0               ; the slot's value is 0 here
      @ nop
        ldw   r0, 0x5555
        ldi   r2, 15
        call  bits
        ldi   r3, 3
pre:    ldw   r0, 0xAAAA
        ldi   r2, 16
        call  bits
        djnz  r3, pre
        ldi   r1, sop         ; 4 symbols SOP, 12 header and CRC, 1 EOP
        ldi   r3, 17
s:      ldm   r0, [r1]+
        ldi   r2, 5
        call  bits
        djnz  r3, s
      @ tgl   0               ; the edge that ends the last bit
      @ tst   0               ; which way did it go?
        jnc   low
      @ clr   0               ; high: one bit time, then low
      @ nop
low:  @ rel   0               ; low for a bit time (3.3 us; 1 us is asked), then let go
        ldi   r2, 16          ; 26.7 us to the next message
gap:  @ nop
        djnz  r2, gap
        jmp   loop

; r2 bits of r0, lsb first: an edge at the start of every bit, one more in the middle of a 1
bits: @ tgl   0
        shr   r0
        jc    one
      @ nop
        djnz  r2, bits
        ret
one:  @ tgl   0
        djnz  r2, bits
        ret

; four nibbles of r0, low one first, into the table at r1 (aligned to 4)
enc:    mov   r2, r0
        ldi   r3, 15
        and   r2, r3
        ldi   r3, tab
        add   r2, r3
        ldm   r2, [r2]
        stm   r2, [r1]+
        shr   r0
        shr   r0
        shr   r0
        shr   r0
        mov   r2, r1
        ldi   r3, 3
        and   r2, r3
        jnz   r2, enc
        ret

        .org  128
tab:    .word 0b11110, 0b01001, 0b10100, 0b10101, 0b01010, 0b01011, 0b01110, 0b01111
        .word 0b10010, 0b10011, 0b10110, 0b10111, 0b11010, 0b11011, 0b11100, 0b11101
sop:    .word 0b11000, 0b11000, 0b11000, 0b10001        ; Sync-1 x3, Sync-2
sym:    .word 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0        ; must follow sop, aligned to 4
        .word 0b01101                                   ; EOP
base:   .word 0x0041          ; GoodCRC, sink, UFP, revision 2.0, no data objects
msg:    .word 0, 0, 0         ; header, CRC low, CRC high
