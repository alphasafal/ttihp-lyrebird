; Bidirectional pin turnaround: drive a line low, release it (an outside pull-up takes it
; high), then drive it again. The engine reports what it reads back each time.
;   out0 and in0 = the same bidirectional pin; PERIOD >= 5 gives the read-back time to settle
;   host: pop 0, 1, 0
        clr   0
        drv   0               ; pull the line low
      @ nop                   ; start the bit timer
        ldi   r0, 0
      @ shi   r0, msb, 0
        push  r0              ; reads 0
        rel   0               ; let go: the pull-up takes the line high
        ldi   r0, 0
      @ shi   r0, msb, 0
        push  r0              ; reads 1
        set   0
        drv   0               ; drive it high ...
      @ clr   0               ; ... and low again on the tick
        ldi   r0, 0
      @ shi   r0, msb, 0
        push  r0              ; reads 0
        halt
