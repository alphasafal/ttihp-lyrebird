#!/usr/bin/env python3
"""Runs what the three participants of the blind trial handed in, as they handed it in.

    python3 blind_trial/check.py [--quick]        needs sigrok-cli

Their scripts expect the kit they were given: their own files in out/ and the tools beside
it. That layout is rebuilt in a temporary directory around the tools as they are in the
repository today, so this also shows that programs written by strangers still run. Every
script has to print PASS and exit with 0.

--quick runs the NEC remote at a hundredth of its real time, which its script offers for
development; at the real 562.5 us per unit it simulates nine million clocks and takes four to
five minutes. Everything else always runs at the real timing.
"""
import shutil, subprocess, sys, tempfile, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
RUNS = [("a", "run_ir_nec.py", "an infrared remote control, NEC protocol", "ir_nec"),
        ("a", "run_nes_pad.py", "a game controller, NES protocol", "spi, nes_gamepad"),
        ("b", "run_dmx512.py", "a DMX512 transmitter", "dmx512"),
        ("b", "run_modbus.py", "a Modbus RTU server", "uart, modbus"),
        ("c", "run_mdio.py", "an MDIO controller, IEEE 802.3 clause 22", "mdio"),
        ("c", "run_usb_pd.py", "a USB Power Delivery message", "usb_power_delivery")]

quick, bad = "--quick" in sys.argv, 0
with tempfile.TemporaryDirectory() as tmp:
    for who, script, what, judge in RUNS:
        kit = Path(tmp) / who
        if not kit.exists():
            shutil.copytree(ROOT / "tools", kit / "tools", ignore=shutil.ignore_patterns("__pycache__"))
            shutil.copytree(ROOT / "examples", kit / "examples")
            (kit / "fw").mkdir()
            shutil.copy(ROOT / "fw" / "uart_tx.s", kit / "fw")
            shutil.copytree(HERE / who, kit / "out")
        args = ["225"] if quick and script == "run_ir_nec.py" else []
        t = time.time()
        r = subprocess.run([sys.executable, script] + args, cwd=kit / "out", capture_output=True, text=True)
        last = ([l for l in r.stdout.splitlines() if l.startswith(("PASS", "FAIL"))] or ["(no verdict)"])[-1]
        good = r.returncode == 0 and last.startswith("PASS")
        bad += not good
        print(f"{'ok  ' if good else 'BAD '} participant {who}: {what}; judge: sigrok's {judge}; {time.time() - t:.0f} s"
              + (" (a hundredth of the real time)" if args else ""), flush=True)
        if not good:
            print(r.stdout[-1500:], r.stderr[-1500:], sep="\n")
print("all six as handed in: PASS" if not bad else f"{bad} of six FAIL")
sys.exit(bool(bad))
