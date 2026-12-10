"""How much slack does the USB receiver have at 22 clocks per bit?  Shrink the bit."""
import random
import test_usb_rx as T
src = open("usb_rx.s").read()
for tb in (22, 20, 18, 16, 15, 14, 13, 12):
    r1 = max(1, round(5 * tb / 22))
    T.IMG, T.LAB = T.assemble(src.replace("rx:     ldi  r1, 5", f"rx:     ldi  r1, {r1}"))
    res, b, mon = T.run(T.mk(random.Random(5), 24), tbit=float(tb), ack=False, period=tb - 3)
    print(f"  USB RX at {tb} clocks/bit ({33/tb:.2f} Mbit/s at 33 MHz), PERIOD {tb-3}, r1 {r1}: {len(res) - len(T.judge(res, ack=False))}/{len(res)} packets right")
