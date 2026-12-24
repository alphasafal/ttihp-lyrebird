#!/usr/bin/env python3
"""Turn a firmware file into a Verilog ROM function for the formal harness."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
from lyre.asm import assemble, disasm

words = assemble(Path(sys.argv[1]).read_text())[0]
print("function [15:0] rom(input [8:0] a);\n  case (a)")
for i, w in enumerate(words):
    print(f"    9'd{i}: rom = 16'h{w:04x};  // {disasm(w, i).strip()}")
print("    default: rom = 16'h0000;\n  endcase\nendfunction")
