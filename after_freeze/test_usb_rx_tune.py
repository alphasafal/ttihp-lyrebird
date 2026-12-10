"""Sample-point tuning of the USB receiver: r1 = timer value loaded after an edge."""
import random
import test_usb_rx as T
src = open("usb_rx.s").read()
conds = ((22 * 0.985, 1.25, 1), (22 * 1.015, 1.25, -1), (22 * 0.985, 2.0, 1), (22.0, 2.5, 2))
print("r1 | " + " | ".join(f"{(22/tb-1)*100:+.1f}% jit{j} skew{k:+d}" for tb, j, k in conds))
for r1 in (4, 6, 7, 8):
    assert "rx:     ldi  r1, 5" in src
    T.IMG, T.LAB = T.assemble(src.replace("rx:     ldi  r1, 5", f"rx:     ldi  r1, {r1}"))
    row = []
    for tb, jit, sk in conds:
        pk = T.mk(random.Random(11), 30)
        res, b, mon = T.run(pk, tbit=tb, jitter=jit, skew=sk, ack=False)
        row.append(f"{len(res) - len(T.judge(res, ack=False))}/{len(res)}")
    print(f"{r1:2d} | " + " | ".join(f"{x:>20s}" for x in row))
