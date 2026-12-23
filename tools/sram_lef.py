#!/usr/bin/env python3
"""The abstract (LEF) of the IHP SRAM macro that the layout flow reads: src/macro/*.lef.

Each supply column of the macro is two Metal4 pins on the same track, VDD! at the bottom and
VDDARRAY! above it, with a gap of 6.64 um between them. The PDK's abstract lays an obstruction
rectangle across every gap. The tile's power stripes run straight up these columns, across the
gap, and since December 2026 the flow's power grid check reports a stripe over an obstruction
as a short (PSM-0043) and stops (PSM-0069).

The macro has no Metal4 in the gaps. This script shows that from the macro's layout (GDS) and
writes a copy of the abstract without the 16 rectangles, and nothing else changed: with them
gone, a gap is obstructed exactly like the rest of its column, by the two slabs that keep
0.26 um from the supply pins on either side.

    tools/sram_lef.py PDK.lef PDK.gds          # check, then write src/macro/<name>.lef
    tools/sram_lef.py --check PDK.lef PDK.gds  # check, and compare with the file in src/macro

The layout flow repeats the comparison on every run (Project.CheckMacroAbstract in
librelane_plugin_route_report.py), against the PDK it is using, with the GDS recognised by
its SHA-256 below.
"""
import hashlib, re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LAYER, GDS_LAYER = "Metal4", 50
NOTICE = """# Changed for Lyrebird by tools/sram_lef.py: the 16 Metal4 obstruction rectangles across the
# gaps between the VDD! and VDDARRAY! pins are removed (there is no Metal4 there in the GDS).
# Everything else is the file of the IHP Open PDK, ihp-sg13g2/libs.ref/sg13g2_sram/lef.
"""
# the layouts this was checked against (IHP-Open-PDK e73adb40, the PDK of the ttihp27a flow)
CHECKED_GDS = {
    "RM_IHPSG13_1P_512x16_c2_bm_bist": "478b0e29801c2c3d285c42b668a2e51f3326efc31c67793b77a5ee7c4ea11bf6",
}


def rects(block):
    """{layer: [(x0, y0, x1, y1, line number in the block)]} of a PIN or OBS block."""
    out, layer = {}, None
    for n, line in enumerate(block):
        t = line.split()
        if t[:1] == ["LAYER"]:
            layer = t[1]
        elif t[:1] == ["RECT"]:
            out.setdefault(layer, []).append((*map(float, t[1:5]), n))
    return out


def open_gaps(lef):
    """Returns (the abstract without the obstructions across the supply gaps, the gaps)."""
    lines = lef.split("\n")

    def block(first, last):
        a = next(i for i, l in enumerate(lines) if l.strip() == first)
        b = next(i for i in range(a, len(lines)) if lines[i].rstrip() == last)
        return a, lines[a:b + 1]

    low = rects(block("PIN VDD!", "  END VDD!")[1])[LAYER]
    high = rects(block("PIN VDDARRAY!", "  END VDDARRAY!")[1])[LAYER]
    at, obs = block("OBS", "  END")
    slabs = rects(obs)[LAYER]
    height = max(r[3] for r in slabs)
    full = [r for r in slabs if r[1] == 0 and r[3] == height]
    gaps, drop = [], set()
    for x0, _, x1, y1, _ in low:
        above = [r for r in high if (r[0], r[2]) == (x0, x1)]
        if not above:
            continue                                    # a column that is VDD! all the way up
        left = max(r[2] for r in full if r[2] <= x0)    # the slabs beside the column
        right = min(r[0] for r in full if r[0] >= x1)
        gap = (left, y1, right, above[0][1])
        gaps.append(gap)
        across = [r for r in slabs if r not in full and r[0] < x1 and r[2] > x0 and r[1] < gap[3] and r[3] > gap[1]]
        assert len(across) == 1, f"expected one obstruction across the gap at x = {x0}"
        r = across[0]
        # what is left of it beside the gap must already be covered by the two slabs
        for a, b in ((r[0], left), (right, r[2])):
            assert a >= b or any(s[0] <= a and s[2] >= b for s in full), f"obstruction at x = {x0} is not covered"
        assert gap[1] < r[1] and r[3] < gap[3], "the obstruction reaches a pin"
        drop.add(at + r[4])
    assert len(gaps) == len(high), "every VDDARRAY! column has a gap below it"
    text = "\n".join(l for i, l in enumerate(lines) if i not in drop)
    return text.replace("VERSION ", NOTICE + "VERSION ", 1), gaps


def metal_in(gds, cell, gaps):
    """The Metal4 shapes of the layout (any datatype, cells flattened) that reach into a gap."""
    import gdstk
    top = next(c for c in gdstk.read_gds(gds).cells if c.name == cell)
    boxes = [p.bounding_box() for p in top.get_polygons() if p.layer == GDS_LAYER]   # paths and sub-cells included
    e = 1e-6
    return len(boxes), [(g, b) for g in gaps for b in boxes
                        if b[0][0] < g[2] - e and b[1][0] > g[0] + e and b[0][1] < g[3] - e and b[1][1] > g[1] + e]


def main():
    check = "--check" in sys.argv
    lef, gds = [Path(a) for a in sys.argv[1:] if a != "--check"]
    cell = lef.stem
    text, gaps = open_gaps(lef.read_text())
    n, hits = metal_in(str(gds), cell, gaps)
    digest = hashlib.sha256(gds.read_bytes()).hexdigest()
    print(f"{cell}: {len(gaps)} gaps of {gaps[0][2] - gaps[0][0]:.2f} x {gaps[0][3] - gaps[0][1]:.2f} um, "
          f"{n} {LAYER} shapes in the layout, {len(hits)} of them in a gap")
    print(f"layout sha256 {digest}" + ("" if CHECKED_GDS.get(cell) == digest else "   (not the one recorded in this script)"))
    if hits:
        sys.exit(f"there is {LAYER} in a gap: {hits[:3]}")
    out = ROOT / "src" / "macro" / lef.name
    if check:
        same = out.read_text() == text and CHECKED_GDS.get(cell) == digest
        print(f"{out.relative_to(ROOT)}: " + ("as generated" if same else "DIFFERENT"))
        sys.exit(0 if same else 1)
    out.parent.mkdir(exist_ok=True)
    out.write_text(text)
    print(f"wrote {out.relative_to(ROOT)} ({len(gaps)} obstruction rectangles fewer than the PDK's)")


if __name__ == "__main__":
    main()
