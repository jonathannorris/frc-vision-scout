"""FRC match-video scouting prototype: score-bar reader, robot detector, field calibration, robot tracker
and review outputs. Command-line entry point: ``frc-vision-scout`` (see ``frc_vision_scout.cli``)."""

__version__ = "0.1.0"

from .moved import install as _install

_install()      # the old names of modules that now live in a season's folder
