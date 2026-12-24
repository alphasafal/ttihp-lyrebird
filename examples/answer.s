; After every rising edge on in0: a pulse on out0 that starts half a period after the edge
; and lasts one period.
        drv   0                 ; out0 drives its pin
loop:   wait  in0.rise          ; block until the input rises
        thalf                   ; restart the bit timer: the next tick is half a period away
      @ set   0                 ; on that tick
      @ clr   0                 ; one period later
        jmp   loop
