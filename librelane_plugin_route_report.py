"""
LibreLane plugin: after detailed routing, print where the router left violations and what
touches what, so that the log of a layout run is enough to see why a floorplan does not route.

The report is read from the router's own DRC files (one per routing pass). Nothing in the
design is changed. LibreLane loads this file automatically (any librelane_plugin_* module in
the directory it runs in); the "meta" block in src/config.json runs the step right after
OpenROAD.DetailedRouting.
"""
import collections
import glob
import os
import re

from librelane.logging import info
from librelane.steps import Step

RE_BBOX = re.compile(r"bbox = \(\s*(\S+),\s*(\S+)\s*\) - \(\s*(\S+),\s*(\S+)\s*\) on Layer (\S+)")
COLS, ROWS = 24, 10


def kind(src):
    """What a violation touches: a power net, a memory macro, the edge of the block, a signal."""
    what, _, name = src.partition(":")
    if name in ("VPWR", "VGND"):
        return "power"
    if ".sram" in name:
        return "macro"
    if what in ("bterm", "pin", "obs"):
        return what
    return "signal"


def read(path):
    out, typ, srcs = [], None, []
    with open(path, encoding="utf8") as f:
        for line in f:
            line = line.strip()
            if line.startswith("violation type:"):
                typ = line.split(":", 1)[1].strip()
            elif line.startswith("srcs:"):
                srcs = line.split(":", 1)[1].split()
            else:
                m = RE_BBOX.match(line)
                if m:
                    x0, y0, x1, y1 = (float(m[i]) for i in range(1, 5))
                    out.append((typ, m[5], srcs, (x0 + x1) / 2, (y0 + y1) / 2))
    return out


@Step.factory.register()
class RouteReport(Step):
    id = "Project.RouteReport"
    name = "Routing Violation Map"
    long_name = "Where Detailed Routing Left Violations"

    inputs = []
    outputs = []

    def run(self, state_in, **kwargs):
        try:
            self.report()
        except Exception as e:                       # a report must never stop the layout run
            info(f"Routing violation map failed: {e!r}")
        return {}, {}

    def report(self):
        files = glob.glob(os.path.join(os.path.dirname(self.step_dir), "*-openroad-detailedrouting", "drt-run-*", "*.drc"))
        files.sort(key=lambda p: int(re.search(r"drt-run-(\d+)", p)[1]))
        if not files:
            info("No routing DRC report found.")
            return
        for p in files:
            info(f"{os.path.relpath(p, os.path.dirname(self.step_dir))}: {len(read(p))} violations")
        v = read(files[-1])
        if not v:
            info("The last routing pass left no violations.")
            return
        w = max(x for *_, x, _ in v) * 1.001
        h = max(y for *_, y in v) * 1.001
        try:
            die = self.config["DIE_AREA"]
            w, h = float(die[2]), float(die[3])
        except Exception:
            pass
        info(f"Last pass, {len(v)} violations; block {w:.0f} x {h:.0f} um.")

        by = collections.Counter((t, layer, " / ".join(sorted(kind(s) for s in srcs))) for t, layer, srcs, _, _ in v)
        info("Violations by kind, layer and what touches what:")
        for (t, layer, pair), n in by.most_common(24):
            info(f"  {n:6d}  {t:16s} {layer:8s} {pair}")

        for title, pick in (("all violations", lambda r: True),
                            ("Metal4 only", lambda r: r[1] == "Metal4"),
                            ("violations that touch a power net", lambda r: any(kind(s) == "power" for s in r[2])),
                            ("violations that touch a memory macro", lambda r: any(kind(s) == "macro" for s in r[2]))):
            grid = [[0] * COLS for _ in range(ROWS)]
            n = 0
            for r in v:
                if pick(r):
                    grid[min(ROWS - 1, int(r[4] / h * ROWS))][min(COLS - 1, int(r[3] / w * COLS))] += 1
                    n += 1
            info(f"Map of {title} ({n}); each cell is {w / COLS:.0f} x {h / ROWS:.0f} um, top of the block first:")
            for row in reversed(grid):
                info("  " + " ".join(f"{c:4d}" if c else "   ." for c in row))

        xs = collections.Counter(round(r[3]) for r in v if r[1] == "Metal4")
        info("Metal4 violations by x (um, rounded): " + ", ".join(f"{x}: {n}" for x, n in xs.most_common(30)))
        ys = collections.Counter(10 * round(r[4] / 10) for r in v)
        info("All violations by y (um, to 10): " + ", ".join(f"{y}: {n}" for y, n in sorted(ys.items())))
        nets = collections.Counter(s.partition(":")[2] for r in v for s in r[2] if kind(s) == "signal")
        info("Signal nets in most violations: " + ", ".join(f"{n} ({c})" for n, c in nets.most_common(25)))
        for r in v[:12]:
            info(f"  e.g. {r[0]} on {r[1]} at ({r[3]:.2f}, {r[4]:.2f}): {' '.join(r[2])}")
