; I2C target (peripheral), 7-bit address, no clock stretching.
;   in0 = SDA, in1 = SCL; out0 = SDA, open drain: OD = 0b0001, OINIT = 0b0001
;   host: push the address shifted left by one first (0x42 -> 0x84). Then pop the bytes a
;         controller writes, and push the bytes it should read (0xFF when there are none).
;         A byte that finds the FIFO to the host full is not acknowledged.
;   33 MHz: tested to 400 kHz (each SCL edge needs a few clocks of reaction)
        pull  r3              ; own address << 1
idle:   set   0               ; release SDA
        wait  in0.fall        ; SDA falls ...
        jlo   in1, idle       ; ... while SCL is high: START
start:  ldi   r2, 0           ; the next byte is the address
        wait  in1.lo
rbyte:  ldi   r1, 8
rbit:   wait  in1.hi          ; SCL high: sample
        shi   r0, msb, 0      ; C = SDA
        jc    one
        wait  in1.lo, in0.hi  ; SDA rising while SCL is high: STOP
        jc    idle
        jmp   more
one:    wait  in1.lo, in0.lo  ; SDA falling while SCL is high: repeated START
        jc    start
more:   djnz  r1, rbit
        jnz   r2, data        ; SCL is low; 8 bits in r0[7:0]
        ldi   r1, 0xFE
        and   r1, r0
        cmp   r1, r3          ; is it our address?
        jnc   idle
        clr   0               ; acknowledge: SDA low for the ninth clock
        wait  in1.hi
        wait  in1.lo
        shr   r0              ; C = R/W
        jc    read
        set   0
        ldi   r2, 1           ; controller writes: receive data bytes
        jmp   rbyte
data:   push  r0, nb          ; a byte written by the controller
        jnc   idle            ; host FIFO full: not acknowledged, ignore the rest of the transfer
        clr   0               ; acknowledge
        wait  in1.hi
        wait  in1.lo
        set   0
        jmp   rbyte
read:   ldi   r0, 0xFF
        pull  r0, nb          ; next byte to send, if the host gave one
        ldi   r1, 8
wbit:   sho   r0, msb, 0      ; SDA = bit while SCL is low
        wait  in1.hi
        tst   0               ; watch SDA while SCL is high, as the receive loop does
        jc    w1
        wait  in1.lo, in0.hi  ; SDA low: a rising SDA is STOP
        jc    idle
        jmp   wnext
w1:     wait  in1.lo, in0.lo  ; SDA high: a falling SDA is a repeated START
        jc    start
wnext:  djnz  r1, wbit
        set   0               ; release SDA for the controller's acknowledge
        wait  in1.hi
        tst   0               ; C = 1: not acknowledged, the controller is done
        jc    idle            ; (branch before the wait: a wait rewrites C)
        wait  in1.lo
        jmp   read
