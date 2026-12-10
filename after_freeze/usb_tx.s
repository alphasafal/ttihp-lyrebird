; usb_tx.s - low-speed USB packet transmitter (flex audit; not part of the repo's fw/)
;   SYNC, NRZI, bit stuffing, CRC16 (appended for DATA0/DATA1 only), EOP.
;   out slot 0 = D-, slot 1 = D+ (push-pull; released when idle).  PERIOD = 21 at 33 MHz.
;   Host: push the PID, then the payload bytes.  The packet ends when the FIFO is found
;   empty at a byte boundary.  Tokens/handshakes are sent raw (no CRC16).
;   r0 = shift register (bit 8 = sentinel), r1 = CRC polynomial or bit counter,
;   r2 = ones left before a stuff bit, r3 = CRC16
start:  outm 0b0011, 0b0001      ; J levels behind released pads
idle:   pull r0                  ; PID
        ldw  r3, 0xFFFF          ; CRC init; also "PID not yet sent" (non-zero)
        shr  r1, r0              ; C = PID bit 0
        jnc  nd
        shr  r1                  ; C = PID bit 1
        jc   isd
nd:     ldih r3, 0               ; 0x00FF = no CRC16 for this packet
isd:    dirm 0b0011, 0b0011      ; drive J
        ldi  r2, 7
sync: @ tglm 0b0011              ; K J K J K J K
        djnz r2, sync
      @ nop                      ; K again: the 1 that ends SYNC
        ldi  r2, 5               ; ... and it counts towards stuffing
        ldi  r1, 8
wloop:  shr  r0                  ; raw bits: PID (8) or CRC16 (16), count in r1
        jc   w1
      @ tglm 0b0011
        ldi  r2, 6
        jmp  wn
w1:   @ nop
        djnz r2, wn
      @ tglm 0b0011              ; stuffed 0
        ldi  r2, 6
wn:     djnz r1, wloop
        jz   r3, eop             ; that was the CRC
        ldi  r1, 0
        cmpi r3, 0xFF
        jc   nextb               ; no CRC16: lfsr with r1 = 0 only shifts r3
        ldw  r1, 0xA001
nextb:  pull r0, nb
        jnc  endp
        ldih r0, 1               ; sentinel above the byte
tb:     shr  r0
        lfsr r3, r1
        jc   t1
      @ tglm 0b0011
        ldi  r2, 6
        jmp  tn
t1:   @ nop
        djnz r2, tn
      @ tglm 0b0011              ; stuffed 0
        ldi  r2, 6
tn:     cmpi r0, 1
        jnc  tb
        jmp  nextb
endp:   jz   r1, eop
        not  r0, r3              ; CRC16 is sent inverted, low bit first
        ldi  r3, 0
        ldi  r1, 16
        jmp  wloop
eop:  @ outm 0b0011, 0b0000      ; SE0 for two bit times
      @ nop
      @ outm 0b0011, 0b0001      ; J for one
      @ dirm 0b0011, 0b0000      ; release
        jmp  idle
