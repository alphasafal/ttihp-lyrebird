; dht22.s - DHT22 / AM2302 single-wire sensor reader (flex audit)
;   slot 0 = data line (open drain), in0 = the same pin.  PRESC = 32 (1 us per engine clock
;   at 33 MHz), PERIOD = 100 (thalf = the 50 us one/zero threshold).
;   Host: push any byte.  Reply: 4 data bytes then status 0 (checksum good) or 2 (bad);
;   or just status 1 when the sensor does not answer.
;   r0 = byte (bit 8 = sentinel), r1 = time constant, r2 = bytes left, r3 = sum
start:  set  0
idle:   pull r0
        clr  0                       ; start pulse, 1.1 ms low
        ldw  r1, 1100
        tld  r1
        wait tick.hi
        set  0
        ldi  r1, 200                 ; every later phase must end within 200 us
        tld  r1
        wait in0.fall, tick.hi       ; sensor answers
        jc   nores
        tld  r1
        wait in0.rise, tick.hi       ; 80 us low
        jc   nores
        tld  r1
        wait in0.fall, tick.hi       ; 80 us high
        jc   nores
        ldi  r0, 0
        ldih r0, 1
        ldi  r2, 5
        ldi  r3, 0
bit:    tld  r1
        wait in0.rise, tick.hi       ; 50 us low before every bit
        jc   nores
        thalf
        wait in0.fall, tick.hi       ; still high after 50 us: a 1
        jnc  b0
        tld  r1
        wait in0.fall, tick.hi
        jc   nores
        shl  r0
        addi r0, 1
        jmp  bx
b0:     shl  r0
bx:     jnc  bit                     ; C = sentinel: byte complete
        djnz r2, data
        ldih r0, 0                   ; fifth byte: checksum
        ldih r3, 0
        cmp  r0, r3
        ldi  r0, 0
        jc   done
        ldi  r0, 2
done:   push r0
        jmp  idle
data:   push r0
        ldih r0, 0
        add  r3, r0
        ldih r0, 1
        jmp  bit
nores:  ldi  r0, 1
        jmp  done
