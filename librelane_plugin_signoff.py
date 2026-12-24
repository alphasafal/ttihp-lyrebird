"""
LibreLane plugin: two steps that make "the layout run passed" mean more.

Project.SlewCapReport  runs after the timing analysis of the finished layout and prints, for
                       every corner, the pins that break a maximum slew or capacitance limit.
                       The flow itself only counts them. It reports and never stops the run.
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

NUM = r"-?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?"


def violators(text):
    """{kind: [(pin, limit, value, slack)]} from OpenSTA's report of violated limits. A long
    pin name is on a line of its own, with its numbers on the next line."""
    kind, name, rows = None, None, collections.defaultdict(list)
    for line in text.splitlines():
        m = re.match(r"\s*max (slew|capacitance|fanout)\s*$", line)
        if m:
            kind, name = m[1], None
            continue
        tok = line.split()
        if not kind or not tok:
            continue
        nums = re.match(rf"^(.*?)\s*({NUM})\s+({NUM})\s+({NUM})\s+\(VIOLATED\)\s*$", line)
        if nums:
            pin = nums[1].strip() or name or "?"
            rows[kind].append((pin, float(nums[2]), float(nums[3]), float(nums[4])))
            name = None
        elif len(tok) == 1 and not set(tok[0]) <= set("-"):
            name = tok[0]
    return rows


def where(pin):
    return "memory macro" if ".sram/" in pin else "port" if "/" not in pin else "cell"


@Step.factory.register()
class SlewCapReport(Step):
    id = "Project.SlewCapReport"
    name = "Slew and capacitance violators"
    long_name = "List the pins over a slew or capacitance limit, per corner"
    inputs = []
    outputs = []

    def run(self, state_in, **kwargs):
        try:
            files = sorted(glob.glob(os.path.join(os.path.dirname(self.step_dir), "*-openroad-stapostpnr", "*", "checks.rpt")))
            if not files:
                warn("no checks.rpt of the post-layout timing analysis was found")
            for path in files:
                corner = os.path.basename(os.path.dirname(path))
                with open(path, encoding="utf8", errors="replace") as f:
                    text = f.read()
                rows = violators(text)
                if not rows:
                    info(f"{corner}: no pin over a slew, capacitance or fanout limit" if "VIOLATED" not in text
                         else f"{corner}: violations that this step could not read; see {path}")
                for kind, found in rows.items():
                    found.sort(key=lambda r: r[3])
                    by = collections.Counter(where(r[0]) for r in found)
                    info(f"{corner}: {len(found)} pins over their max {kind}: "
                         + ", ".join(f"{n} on a {w}" for w, n in by.most_common()))
                    for pin, limit, value, slack in found[:12] + [r for r in found[12:] if where(r[0]) == "memory macro"]:
                        info(f"  {pin:44} limit {limit:8.4f}  value {value:8.4f}  slack {slack:8.4f}")
            for path in sorted(glob.glob(os.path.join(os.path.dirname(self.step_dir), "*-openroad-stapostpnr", "*", "mem_pins.rpt"))):
                with open(path, encoding="utf8", errors="replace") as f:
                    lines = [x.rstrip() for x in f.read().splitlines() if x.strip()]
                info(f"{os.path.basename(os.path.dirname(path))}: timing at the memory macros' data inputs ({len(lines)} lines)")
                for line in lines[:520]:
                    info("  | " + line)
        except Exception as e:                       # a report: whatever goes wrong here must not cost the run
            warn(f"the slew and capacitance report failed ({type(e).__name__}: {e}); the run goes on")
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
