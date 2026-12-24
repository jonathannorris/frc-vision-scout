"""Old names of modules that moved into a season's folder: frc_vision_scout.shots is frc_vision_scout.seasons.y2026.shots, the very same module.

For the scripts in experiments/ and in work folders, for tests, and for commands such as `python -m frc_vision_scout.fuel --match ...`. Code of the package itself
imports from the new place. Installed once, by the package's __init__; it is asked only for names that no file answers to."""
import importlib
import importlib.abc
import importlib.machinery
import os
import sys

PACKAGE = __name__.rpartition(".")[0]
MOVED = {name: f"{PACKAGE}.seasons.y2026.{name}" for name in (
    "shots", "shots_detect", "shots_fastfit", "shots_fit", "shots_gpu", "shots_relabel", "shots_verify", "view_launches", "view_balls", "view_passes",
    "fuel", "fuel_lost", "fuel_plot", "fuel_range", "fuel_validate", "fuel_views", "standstill", "results_screen", "right_play")}

OWN: dict = {}      # a moved module's own spec


class OldNames(importlib.abc.MetaPathFinder, importlib.abc.InspectLoader):
    def find_spec(self, fullname, path=None, target=None):
        package, _, name = fullname.rpartition(".")
        return importlib.machinery.ModuleSpec(fullname, self) if package == PACKAGE and name in MOVED else None

    def create_module(self, spec):
        m = importlib.import_module(MOVED[spec.name.rpartition(".")[2]])
        OWN[m.__name__] = m.__spec__
        return m

    def exec_module(self, module):
        module.__spec__ = OWN[module.__name__]      # the import system has just written the old name's over it

    def get_source(self, fullname):      # python -m <old name>
        return f"import runpy\nrunpy.run_module({MOVED[fullname.rpartition('.')[2]]!r}, run_name='__main__', alter_sys=True)\n"

    def is_package(self, fullname):
        return False


def check(folder: str) -> None:
    """A copy of the code that was updated without deleting may still hold the old files. They would win over the table above, and scripts would run old code
    without a word."""
    left = sorted(f for f in os.listdir(folder) if f.endswith(".py") and f[:-3] in MOVED)
    if left:
        raise ImportError(f"old files in {folder}: {', '.join(left)}: delete them, they live in seasons/y2026 now")


def install() -> None:
    check(os.path.dirname(os.path.abspath(__file__)))
    if not any(type(f).__name__ == "OldNames" for f in sys.meta_path):
        sys.meta_path.append(OldNames())
