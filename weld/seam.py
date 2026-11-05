"""Backward-compatibility shim.

Seam moved to core/models.py — it is shared data, not weld-only.
Import it from there in new code:  from core.models import Seam
"""
from core.models import Seam

__all__ = ["Seam"]
