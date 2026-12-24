"""Shared by run_dmx512.py and run_modbus.py: hand a recording to sigrok-cli and keep, for
every annotation, where it starts and ends (in samples; one sample is one chip clock)."""
import re, subprocess, sys, tempfile
from pathlib import Path
sys.dont_write_bytecode = True                          # leave nothing in tools/
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "tools"))
from lyre.asm import assemble
from lyre.isa import SP_PROG, UI, maddr
from lyre.lab import HZ, Rec, start
from lyre.models import Bench


def failed(kind, value, trace):
    sys.__excepthook__(kind, value, trace)
    print("FAIL the script stopped with", kind.__name__)


sys.excepthook = failed                                 # Python then exits with 1


def program(name):
    return assemble((HERE / name).read_text())          # words, symbols


def decode(buf, nch, decoders, show):
    """[(first sample, last sample, text)] of the annotation classes `show`, in time order."""
    with tempfile.NamedTemporaryFile(suffix=".bin", dir=HERE) as f:
        f.write(buf); f.flush()
        r = subprocess.run(["sigrok-cli", "-i", f.name, "-I", f"binary:numchannels={nch}:samplerate={HZ}",
                            "-P", decoders, "-A", show, "--protocol-decoder-samplenum"],
                           capture_output=True, text=True)
    if r.returncode or r.stderr.strip():
        raise RuntimeError("sigrok-cli: " + r.stderr.strip()[:600])
    found = [re.match(r"(\d+)-(\d+) [\w-]+: (.*)", l) for l in r.stdout.splitlines()]
    return [(int(m[1]), int(m[2]), m[3].strip()) for m in found]
