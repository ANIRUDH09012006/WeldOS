"""core/ — shared models and the job coordinator.

core/ is the ONLY place that talks to both weld/ and robot/.
weld/ and robot/ never import each other.
"""
from core.models import Seam

__all__ = ["Seam"]
