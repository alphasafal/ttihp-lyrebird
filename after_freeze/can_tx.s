; can_tx.s - CAN 2.0A transmitter: bit stuffing, CRC-15, arbitration, ACK check (flex audit)
;   slot 0 = bus (open drain here; TX to a transceiver in real life), in0 = bus.
;   PERIOD = bit time / 3 - 1: tick 0 drives, tick 2 samples (66.7 %).
;   Host pushes the unstuffed frame, low bit first in every byte:
;     byte 0 = 0b00001 ID9 ID10 SOF (three bits then a marker), then 8 bits per byte:
;     ID8..ID1 | ID0 RTR IDE r0 DLC3..0 | data bytes (each bit-reversed).
;   Reply: 0 = sent and acknowledged, 1 = no ACK, 2 = arbitration lost.
;   r0 = shift register with marker, r1 = polynomial (0 once the CRC is loaded),
;   r2 = equal bits left before a stuff bit, r3 = CRC-15 (mirrored: bit 0 goes out first)
ctx:    set  0
cidle:  pull r0
        ldw  r1, 0x4CD1
        ldi  r3, 0
bfree:  ldi  r2, 33                  ; wait for 11 recessive bit times
bf1:  @ tst  0
        jnc  bfree
        djnz r2, bf1
prep:   shr  r0                      ; C = next bit
        jz   r0, nextb               ; that was the marker
        lfsr r3, r1
        jc   wrec
        jhi  in0, dnew               ; previous bit was recessive: a new run
        djnz r2, ddrv
      @ clr  0                       ; fifth dominant bit in a row
      @ nop
      @ nop
      @ set  0                       ; recessive stuff bit
      @ nop
      @ tst  0
        jnc  lost
        ldi  r2, 4
        jmp  prep
dnew:   ldi  r2, 4
ddrv: @ clr  0
      @ nop
      @ nop
        jmp  prep
wrec:   jlo  in0, rnew
        djnz r2, rdrv
      @ set  0                       ; fifth recessive bit in a row
      @ nop
      @ tst  0
        jnc  lost
      @ clr  0                       ; dominant stuff bit
      @ nop
      @ nop
        ldi  r2, 4
        jmp  prep
rnew:   ldi  r2, 4
rdrv: @ set  0
      @ nop
      @ tst  0                       ; sent recessive, read dominant: arbitration lost
        jnc  lost
        jmp  prep
nextb:  pull r0, nb
        jnc  nomore
        ldih r0, 1                   ; marker above the byte
        jmp  prep
nomore: jz   r1, tail
        ldw  r1, 0x8000
        mov  r0, r3                  ; 15 CRC bits, marker in bit 15
        or   r0, r1
        ldi  r1, 0
        jmp  prep
tail: @ set  0                       ; CRC delimiter
      @ nop
      @ nop
      @ nop                          ; ACK slot
      @ nop
      @ tst  0
        ldi  r0, 0
        jnc  fin
        ldi  r0, 1
fin:    push r0
        ldi  r2, 33                  ; ACK delimiter, EOF, intermission
gap:  @ nop
        djnz r2, gap
        jmp  cidle
lost:   pull r0, nb                  ; drop the rest of the frame
        jc   lost
        ldi  r0, 2
        jmp  fin
