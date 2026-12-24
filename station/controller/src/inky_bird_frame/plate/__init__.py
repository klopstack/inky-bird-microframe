"""Deterministic plate compositor (wave 5 grammar, 2026-10-06).

Species-general (D-024): every datum comes from the validated profile.
Modules: constants (geometry/data), fonts (pen+wrap), layout (River),
imaging (zone ops), chrome (title/scale/stamps), text_panels (columns),
compose (orchestrator).
"""
from .compose import compose  # noqa: F401
from .constants import W, H  # noqa: F401
