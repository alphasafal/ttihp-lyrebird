"""Low-speed USB transmitter on the golden model, checked by an independent line decoder."""
import random, sys
from bench2 import *
from usb_models import *

DM, DP = ("uio", 0), ("uio", 1)
SRC = open("usb_tx.s").read()

def run(packets, period=21, stream_gap=0, verbose=False):
    """packets: list of (bytes pushed to the FIFO, expected bytes on the wire)."""
    mon = UsbMon(DM, DP, div=period + 1)
    b = Bench2(mon, pull=0xFD)                       # D- pulled up, D+ pulled down
    img, lab = assemble(SRC)
    b.load(img)
    setup(b, 0, 0, period, pins={8: 0, 9: 1})
    b.tick(50)
    for pushed, expect in packets:
        n0 = len(mon.packets)
        first = pushed[:4]; rest = pushed[4:]
        b.push(0, *first)
        for x in rest:                               # stream the rest at the host-port rate
            b.tick(stream_gap)
            b.push(0, x)
        b.until(lambda: len(mon.packets) > n0, 40 * (period + 1) * (len(expect) + 4))
        b.tick(4 * (period + 1))
        p = mon.packets[-1]
        ok = (p["bytes"] == bytes(expect) and p["sync_ok"] and p["stuff_err"] == 0 and p["grid_err"] == 0
              and p["extra_bits"] == 0 and p["se0_clocks"] == 2 * (period + 1)
              and p["j_after_clocks"] == period + 1)
        if verbose or not ok:
            print("  pushed", bytes(pushed).hex(), "wire", p["bytes"].hex(), "expect", bytes(expect).hex(),
                  {k: p[k] for k in ("sync_ok", "stuff_err", "grid_err", "extra_bits", "se0_clocks", "j_after_clocks", "nbits_line")})
        if not ok: return False, b, mon
    return (not late(b, 0) and not b.pads.contention and not mon.glitches), b, mon

if __name__ == "__main__":
    rng = random.Random(7)
    pk = []
    pk.append((bytes([0xD2]), bytes([0xD2])))                                   # ACK handshake
    pk.append((bytes([0x5A]), bytes([0x5A])))                                   # NAK
    pk.append((token(0x69, 0x15, 0xE), token(0x69, 0x15, 0xE)))                 # IN token, raw
    pk.append((token(0x2D, 0x7F, 0xF), token(0x2D, 0x7F, 0xF)))                 # stuffing in a token
    pk.append((bytes([0x4B]), data_pkt(0x4B, b"")))                             # zero-length DATA1
    pk.append((bytes([0xC3, 0xFF, 0xFF, 0xFF]), data_pkt(0xC3, b"\xff\xff\xff")))  # heavy stuffing
    pk.append((bytes([0x4B, 0x00, 0x00, 0x00]), data_pkt(0x4B, b"\0\0\0")))
    for _ in range(40):
        n = rng.randrange(0, 4)
        pl = bytes(rng.choice([0xFF, 0x7E, 0xFC, 0x3F, rng.randrange(256)]) for _ in range(n))
        pid = rng.choice([0xC3, 0x4B])
        pk.append((bytes([pid]) + pl, data_pkt(pid, pl)))
    ok, b, mon = run(pk)
    print("USB LS TX, PERIOD 21 (22 clocks/bit, 1.5 Mbit/s at 33 MHz), preloaded packets (<= 4 FIFO bytes):",
          "PASS" if ok else "FAIL", f"({len(mon.packets)} packets, LATE={late(b,0)})")
    # 8-byte payloads: the host must refill the 4-byte FIFO while the packet is on the wire.
    for gap in (128, 176, 200, 400):
        pk8 = []
        for _ in range(20):
            pl = bytes(rng.choice([0xFF, rng.randrange(256)]) for _ in range(8))
            pk8.append((bytes([0xC3]) + pl, data_pkt(0xC3, pl)))
        ok, b, mon = run(pk8, stream_gap=gap)
        print(f"  8-byte DATA0, host refills one byte per {gap} clocks:", "PASS" if ok else "FAIL (packet cut short)")
    # how fast can the same program go?
    for period in (21, 19, 18, 17, 16, 14, 12):
        ok, b, mon = run(pk[:20], period=period)
        print(f"  PERIOD {period} ({period+1} clocks/bit = {33/(period+1):.2f} Mbit/s at 33 MHz):", "PASS" if ok else "FAIL", "LATE" if late(b, 0) else "")

    # one continuous host-port frame: PID and payload pushed at a uniform spacing from the start
    def uniform(gap, n=12):
        mon = UsbMon(DM, DP, div=22); b = Bench2(mon, pull=0xFD); img, lab = assemble(SRC); b.load(img)
        setup(b, 0, 0, 21, pins={8: 0, 9: 1}); b.tick(50); good = 0
        r2 = random.Random(21)
        for _ in range(n):
            pl = bytes(r2.choice([0xFF, r2.randrange(256), r2.randrange(256)]) for _ in range(8)); n0 = len(mon.packets)
            for x in bytes([0xC3]) + pl:
                b.push(0, x); b.tick(gap - 1)
            b.tick(22 * 60)
            good += len(mon.packets) > n0 and mon.packets[-1]["bytes"] == data_pkt(0xC3, pl) and mon.packets[-1]["grid_err"] == 0
        return good, n
    for gap in (128, 150, 176, 190, 210, 256):
        g, n = uniform(gap)
        print(f"  8-byte DATA0 streamed in one frame, one FIFO byte per {gap} clocks (SCK = clk/{gap//16}): {g}/{n} packets intact")
