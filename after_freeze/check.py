#!/usr/bin/env python3
"""Run every measurement script here and require the nominal results. The scripts also explore
where each program stops working; those lines are measurements, not requirements.

    python3 after_freeze/check.py        # writes after_freeze/results.txt, exits 1 on a miss
"""
import re, subprocess, sys
from pathlib import Path
HERE = Path(__file__).resolve().parent
NEED = {   # script: lines that must appear (regular expressions)
    "test_usb_tx.py": [r"USB LS TX, PERIOD 21 .* preloaded packets .*: PASS \(47 packets, LATE=0\)", r"PERIOD 19 .*: PASS"],
    "test_usb_rx.py": [r"nominal 22\.00 clocks/bit: 36/36 packets right; ACK turnaround 3\.18\.\.3\.18 bit times .* contention=0",
                       r"\+1\.5% rate\), jitter \+-0, .*: 40/40", r"-1\.5% rate\), jitter \+-0, .*: 40/40"],
    "test_can.py": [r"CAN TX  500\.0 kbit/s .*: 32/32 frames received with good CRC and ACKed; LATE=0",
                    r"no receiver ACK: .* PASS", r"arbitration against a lower ID .* PASS", r"arbitration against a higher ID .* PASS"],
    "test_dht22.py": [r"good frame \(timing tolerance \+-8%\): .* PASS", r"bad checksum: .* PASS", r"no sensor \(timeout\): .* PASS"],
    "test_lin_jtag.py": [r"LIN at +19200 baud .*: PASS", r"LIN at +9600 baud .*: PASS", r"JTAG TCK = clk/6 .* PASS LATE=0"],
    "test_i2s.py": [r"one byte per 176 clocks \(needed: 176\): 120/120 samples right, channel order ok: True"],
    "test_par8080.py": [r"8080 parallel write, 24 bytes: PASS"],
    "test_eth.py": [r"Manchester TX, unrolled, PERIOD 1: .* every half bit exact LATE=0"],
    "test_two_line.py": [r"two_line_rx \(8 words\), clean: (\[.*\]) sent \1"],
    "test_usb_rx_fast.py": [r"USB RX at 22 clocks/bit .*: 24/24 packets right"],
    "test_usb_rx_tune.py": [r" 4 \| +30/30 \| +30/30"],
}
bad, log = [], []
for script, need in NEED.items():
    r = subprocess.run([sys.executable, script], cwd=HERE, capture_output=True, text=True)
    log.append(f"=== {script}\n{r.stdout}{r.stderr}")
    if r.returncode: bad.append(f"{script}: exit code {r.returncode}")
    bad += [f"{script}: missing /{n}/" for n in need if not re.search(n, r.stdout)]
(HERE / "results.txt").write_text("\n".join(log))
print("\n".join(bad) if bad else f"after_freeze: {sum(map(len, NEED.values()))} nominal results in {len(NEED)} scripts, all as required")
sys.exit(1 if bad else 0)
