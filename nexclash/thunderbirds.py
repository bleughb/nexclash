"""Thunderbirds (Grandslam, 1989, 128K) - engine 'thunderbirds': the moving figures as hardware sprites over the game's own
screen. Analysis only so far: facts, design and hook sites are in games/thunderbirds.md and docs/sites/thunderbirds.json.
The engine itself (hooks, build, verify) is the builder's next step.
"""
from . import sitetable
from .detectors import is_thunderbirds      # noqa: F401  (the registry's detector)

T = sitetable.load('thunderbirds')
S = T.site
