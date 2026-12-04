; I2C controller (single master, honours clock stretching).
;   out0/in0 = SDA, out1/in1 = SCL, both open-drain: OD = 0b0011, OINIT = 0b0011
;   PERIOD = quarter of a bit - 1   (60 MHz: 149 -> 100 kHz, 37 -> 395 kHz)
;   host command byte: bit0 START first, bit1 no data phase, bit2 READ,
;                      bit3 NAK the byte just read, bit4 STOP afterwards
;     write: push cmd, push data -> pop 0 (acked) or 1 (not acked)
;     read : push cmd            -> pop data
cmd:    pull  r3
        shr   r3              ; C = START?
        jnc   data
      @ set   0               ; (repeated) START: SDA high, SCL high, SDA low, SCL low
      @ set   1
        wait  in1.hi
      @ clr   0
      @ clr   1
data:   shr   r3              ; C = no data phase?
        jc    skip
        shr   r3              ; C = READ?
        jc    read
        pull  r0              ; ---- write a byte
        ldi   r1, 8
wbit: @ sho   r0, msb, 0      ; SDA = next bit while SCL is low
      @ set   1               ; SCL high
        wait  in1.hi          ; the target may stretch the clock
      @ nop
      @ clr   1               ; SCL low
        djnz  r1, wbit
      @ set   0               ; release SDA for the acknowledge bit
      @ set   1
        wait  in1.hi
      @ shi   r0, msb, 0      ; 0 = acknowledged
      @ clr   1
        push  r0
        jmp   wdone
read:   ldi   r1, 8           ; ---- read a byte
        set   0               ; release SDA
rbit: @ nop
      @ set   1
        wait  in1.hi
      @ shi   r0, msb, 0
      @ clr   1
        djnz  r1, rbit
        shr   r3              ; C = NAK?
        jc    rack
        clr   0               ; acknowledge: hold SDA low for one clock
rack: @ nop
      @ set   1
        wait  in1.hi
      @ nop
      @ clr   1
        set   0
        push  r0
        jmp   rdone
skip:   shr   r3
wdone:  shr   r3
rdone:  shr   r3              ; C = STOP?
        jnc   cmd
      @ clr   0               ; STOP: SDA low, SCL high, SDA high
      @ set   1
        wait  in1.hi
      @ set   0
      @ jmp   cmd             ; bus-free time
