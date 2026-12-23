"""
LibreLane plugin: before anything is placed, check the SRAM macro's abstract in src/macro.

src/macro/*.lef is the PDK's abstract without the 16 obstruction rectangles that cross the
gaps between the macro's VDD! and VDDARRAY! pins (tools/sram_lef.py says why, and shows from
the macro's layout that there is no metal there). This step makes sure that still holds for
the PDK this run is using: it builds the file again from the PDK's own LEF and compares, and
it compares the SHA-256 of the PDK's GDS with the one the layout check was run on. Any
difference stops the run, because the abstract could then no longer be trusted.

A second step, Project.PowerGridReport, runs OpenROAD's power grid check right after the
macros have been connected to the grid (src/pdn_check.tcl) and prints the verdict. It is a
report: the check that can stop the run is the one in OpenROAD.IRDropReport, after routing.

LibreLane loads this file automatically (any librelane_plugin_* module in the directory it
runs in); the "meta" block in src/config.json says where the steps run.
"""
import hashlib
import importlib.util
import os

from librelane.logging import info
from librelane.state import DesignFormat
from librelane.steps import Step, StepError
from librelane.steps.openroad import OpenROADStep

HERE = os.path.dirname(os.path.abspath(__file__))


def load_tool():
    spec = importlib.util.spec_from_file_location("sram_lef", os.path.join(HERE, "tools", "sram_lef.py"))
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)
    return tool


@Step.factory.register()
class CheckMacroAbstract(Step):
    id = "Project.CheckMacroAbstract"
    name = "Macro Abstract Check"
    long_name = "Check the SRAM Abstract Against the PDK"

    inputs = []
    outputs = []

    def run(self, state_in, **kwargs):
        tool = load_tool()
        for name, macro in (self.config["MACROS"] or {}).items():
            gds, lef = str(macro.gds[0]), str(macro.lef[0])
            pdk_lef = os.path.join(os.path.dirname(os.path.dirname(gds)), "lef", name + ".lef")
            with open(pdk_lef, encoding="utf8") as f:
                want, gaps = tool.open_gaps(f.read())
            with open(lef, encoding="utf8") as f:
                if f.read() != want:
                    raise StepError(f"{lef} is not what tools/sram_lef.py makes from {pdk_lef}")
            with open(gds, "rb") as f:
                digest = hashlib.sha256(f.read()).hexdigest()
            if tool.CHECKED_GDS.get(name) != digest:
                raise StepError(f"{gds} (sha256 {digest}) is not the layout the gaps were checked in; run tools/sram_lef.py on it")
            info(f"{name}: the abstract in src/macro is the PDK's without the {len(gaps)} obstructions across the "
                 f"supply gaps, and the PDK's layout is the one the gaps were checked in (sha256 {digest[:16]}...).")
        return {}, {}


@Step.factory.register()
class PowerGridReport(OpenROADStep):
    id = "Project.PowerGridReport"
    name = "Power Grid Report"
    long_name = "Check the Power Grid With the Macros Connected"

    inputs = [DesignFormat.ODB]
    outputs = []

    def get_script_path(self):
        return os.path.join(HERE, "src", "pdn_check.tcl")
