; I2C controller (single master, honours clock stretching).
;   out0/in0 = SDA, out1/in1 = SCL, both open-drain: OD = 0b0011, OINIT = 0b0011
;   PERIOD = quarter of a bit - 1. At 33 MHz: 82 -> Standard mode, 98 kHz;
;                                             21 -> Fast mode, 359 kHz.
;   SCL low lasts two ticks. SCL high lasts two ticks counted from the moment SCL is seen
;   high (so a target that stretches the clock still gets a full high phase). START hold,
;   repeated-START setup and STOP setup are two ticks each. SDA never moves sooner than one
;   tick after SCL fell (the bus needs 300 ns there, for the fall of SCL).
;   host command byte: bit0 START first, bit1 no data phase, bit2 READ,
;                      bit3 NAK the byte just read, bit4 STOP afterwards
;     write: push cmd, push data -> pop 0 (acked) or 1 (not acked)
;     read : push cmd            -> pop data
      @ nop
        trd   r2              ; r2 = PERIOD (the timer was just reloaded)
        add   r2, r2
        addi  r2, 1           ; r2 = two ticks - 1: "tld r2" ends a phase two ticks later
cmd:    pull  r3
        shr   r3              ; C = START?
        jnc   data
      @ set   0               ; (repeated) START: SDA high, SCL high, SDA low, SCL low
      @ set   1
        wait  in1.hi
        tld   r2
      @ clr   0
        tld   r2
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
        tld   r2
      @ clr   1               ; SCL low
        djnz  r1, wbit
      @ set   0               ; release SDA for the acknowledge bit
      @ set   1
        wait  in1.hi
        tld   r2
      @ shi   r0, msb, 0, clr 1   ; 0 = acknowledged; SCL low
        push  r0
        jmp   wdone
read:   ldi   r1, 8           ; ---- read a byte
        set   0               ; release SDA
rbit: @ nop
      @ set   1
        wait  in1.hi
        tld   r2
      @ shi   r0, msb, 0, clr 1   ; sample SDA (stable while SCL is high); SCL low
        djnz  r1, rbit
        shr   r3              ; C = NAK?
        jc    rack
      @ clr   0               ; acknowledge: SDA low a quarter bit after SCL fell, for one clock
        jmp   rhi
rack: @ nop
rhi:  @ set   1
        wait  in1.hi
        tld   r2
      @ clr   1
      @ set   0               ; ... and released a quarter bit after SCL fell again
        push  r0
        jmp   rdone
skip:   shr   r3
wdone:  shr   r3
rdone:  shr   r3              ; C = STOP?
        jnc   cmd
      @ clr   0               ; STOP: SDA low, SCL high, SDA high
      @ set   1
        wait  in1.hi
        tld   r2
      @ set   0
      @ jmp   cmd             ; bus-free time
