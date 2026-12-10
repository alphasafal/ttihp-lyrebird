; usb_rx.s - low-speed USB receive side on three engines (flex audit; not part of fw/)
; ---------------------------------------------------------------------------------------
; Engine A "rx": clock recovery, NRZI decode, bit unstuffing, EOP; bytes to the host FIFO.
;   in0 = D-, in1 = D+, in2 = flag 7.  PERIOD = 19 (tick, jc, late @ = 22 clocks per bit).
;   r0 = byte, r1 = timer value after an edge, r2 = ones left, r3 = bits left
;   flags: 0 = decoded bit, 1 = bit strobe (toggles), 2 = packet body, 3 = packet counter,
;          7 = line state (1 = K)
rx:     ldi  r1, 5
idle:   clrf 7
        wait in0.fall                ; SOP: J -> K
        setf 7
        ldi  r2, 3
sy:     wait in0.rise                ; six more SYNC edges
        wait in0.fall
        djnz r2, sy
        tld  r1
      @ nop                          ; middle of SYNC bit 6
      @ nop                          ; SYNC bit 7 (K K = 1)
        setf 2
        ldi  r2, 5                   ; that 1 counts towards stuffing
        ldi  r3, 8
next:   jhi  in2, wK
wJ:     wait in0.fall, tick.hi       ; J: watch D-
        jc   sJ
        tld  r1                      ; edge: re-phase, sample mid-bit
sJ:   @ shi  r0, lsb, 0              ; D- still high = data 1
        jnc  chJ
one:    setf 0
        tglf 1
        djnz r2, cnt
        jhi  in2, stK                ; six ones: the next bit is a stuffed 0, an edge
        wait in0.fall, tick.hi
        jmp  st2
stK:    wait in1.fall, tick.hi
st2:    jc   st3
        tld  r1                      ; re-phase on it
st3:  @ nop                          ; its sample point; the bit is dropped
        tglf 7
        ldi  r2, 6
cnt:    djnz r3, next
        push r0, nb
        ldi  r3, 8
        jmp  next
wK:     wait in1.fall, tick.hi       ; K: watch D+
        jc   sK
        tld  r1
sK:   @ shi  r0, lsb, 1              ; D+ still high = data 1
        jc   one
        jlo  in0, eop                ; both lines low: SE0
zero:   clrf 0
        tglf 1
        tglf 7
        ldi  r2, 6
        jmp  cnt
chJ:    jlo  in1, eop
        jmp  zero
eop:    clrf 2
        tglf 1                       ; wake the CRC engine
        tglf 3
        wait in0.rise                ; SE0 -> J
        jmp  idle
; ---------------------------------------------------------------------------------------
; Engine B "crc": CRC16 over the decoded bits after the PID.  in0 = flag 0, in1 = flag 1,
;   in2 = flag 2.  Sets flag 4 when the residual is right at EOP.
crc:    ldw  r1, 0xA001
        ldw  r2, 0xB001
c0:     wait in2.rise
        clrf 4
        ldi  r0, 8
cp:     wait in1.rise, in1.fall      ; the 8 PID bits
        jlo  in2, c0
        djnz r0, cp
        ldw  r3, 0xFFFF
cd:     wait in1.rise, in1.fall
        jlo  in2, cf
        tst  0
        lfsr r3, r1
        jmp  cd
cf:     cmp  r3, r2
        jnc  c0
        setf 4
        jmp  c0
; ---------------------------------------------------------------------------------------
; Engine C "ack": answers a packet whose CRC16 was good with an ACK handshake.
;   in0 = flag 3, in1 = D-, in2 = flag 4.  out slot 0 = D-, slot 1 = D+.  PERIOD = 21.
ack:    outm 0b0011, 0b0001
a0:     wait in0.rise, in0.fall      ; a packet ended
        wait in1.rise                ; SE0 -> J
        jlo  in2, a0
      @ nop                          ; inter-packet delay
      @ nop
      @ dirm 0b0011, 0b0011          ; drive J
        ldw  r0, 0xD280              ; SYNC, ACK
        ldi  r1, 16
aw:     shr  r0
        jc   a1
      @ tglm 0b0011
        jmp  an
a1:   @ nop
an:     djnz r1, aw
      @ outm 0b0011, 0b0000          ; SE0
      @ nop
      @ outm 0b0011, 0b0001          ; J
      @ dirm 0b0011, 0b0000          ; release
        jmp  a0
