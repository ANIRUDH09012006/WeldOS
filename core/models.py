"""Shared data models — owned by NEITHER weld/ nor robot/.

A Seam is just geometry: two points in mm in the CAD model's frame.
weld/ reads it to know *what* to weld, robot/ reads it to know
*where* to move. Neither module owns it, so neither can change it
in a way that breaks the other. That is the whole point of core/.

Coordinates are [x, y, z] in millimetres.
"""
from dataclasses import dataclass, field

from cad.geometry import direction, length_mm


@dataclass
class Seam:
    id: str = "Seam-01"
    start: list = field(default_factory=lambda: [0.0, 0.0, 0.0])
    end: list = field(default_factory=lambda: [200.0, 0.0, 0.0])

    @property
    def length_mm(self) -> float:
        return length_mm(self.start, self.end)

    @property
    def direction(self) -> list:
        return direction(self.start, self.end)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "start": [float(v) for v in self.start],
            "end": [float(v) for v in self.end],
            "length_mm": round(self.length_mm, 3),
            "direction": [round(v, 6) for v in self.direction],
        }
