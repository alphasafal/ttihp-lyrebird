"""
LibreLane plugin: two steps that make "the layout run passed" mean more.

Project.SlewCapReport  runs after the timing analysis of the finished layout and prints, for
                       every corner, the pins that break a maximum slew or capacitance limit.
                       The flow itself only counts them.
Project.AntennaGate    runs near the end and stops the run if the last antenna check left any
                       net over the limit. The flow itself reports "Antenna Failed" and carries
                       on, and Tiny Tapeout's precheck runs no antenna rule: two layout runs of
                       this project "passed" that way with three antenna entries, and their
                       author wrote that there were none.

LibreLane loads this file by itself (any librelane_plugin_* module in the directory it runs
in). The "meta" block of src/config.json places the two steps.
"""
import collections
import glob
import os
import re

from librelane.logging import info, warn
from librelane.steps import Step, StepError


@Step.factory.register()
class SlewCapReport(Step):
    id = "Project.SlewCapReport"
    name = "Slew and capacitance violators"
    long_name = "List the pins over a slew or capacitance limit, per corner"
    inputs = []
    outputs = []

    def run(self, state_in, **kwargs):
        files = sorted(glob.glob(os.path.join(os.path.dirname(self.step_dir), "*-openroad-stapostpnr", "*", "checks.rpt")))
        if not files:
            warn("no checks.rpt of the post-layout timing analysis was found")
        for path in files:
            corner, kind, rows = os.path.basename(os.path.dirname(path)), None, collections.defaultdict(list)
            with open(path, encoding="utf8", errors="replace") as f:
                for line in f:
                    m = re.match(r"\s*max (slew|capacitance|fanout)\s*$", line)
                    if m:
                        kind = m[1]
                    elif kind and "VIOLATED" in line:
                        rows[kind].append(line.split())
            if not rows:                                        # nothing recognised: show the file as it is
                with open(path, encoding="utf8", errors="replace") as f:
                    for line in [x.rstrip() for x in f if x.strip()][:30]:
                        info(f"{corner}: {line}")
            for kind, found in rows.items():
                found.sort(key=lambda r: float(r[3]))            # pin, limit, value, slack
                macro = sum(1 for r in found if ".sram" in r[0])
                ports = sum(1 for r in found if "/" not in r[0])
                info(f"{corner}: {len(found)} pins over their max {kind} ({macro} on a memory macro, {ports} on a port of the block)")
                for r in found[:25]:
                    info(f"  {r[0]:60} limit {r[1]:>8}  value {r[2]:>8}  slack {r[3]:>8}")
        return {}, {}


@Step.factory.register()
class AntennaGate(Step):
    id = "Project.AntennaGate"
    name = "Antenna gate"
    long_name = "Stop the run if an antenna violation is left"
    inputs = []
    outputs = []

    def run(self, state_in, **kwargs):
        nets = state_in.metrics.get("antenna__violating__nets")
        pins = state_in.metrics.get("antenna__violating__pins")
        if nets is None or pins is None:
            raise StepError("no antenna check has reported: the gate cannot say the layout is clean")
        if nets or pins:
            raise StepError(f"the last antenna check left {nets} nets and {pins} pins over the limit")
        info("The last antenna check left no net and no pin over the limit")
        return {}, {}
