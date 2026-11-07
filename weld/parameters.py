"""Weld parameters — weld/ ONLY. No robot code here.

These are the settings for the welding power source / torch:
process, current, voltage, wire feed, travel speed, material.
A WeldParameters object is data, not hardware: it can be saved,
loaded and validated without a welder connected.
"""
from dataclasses import dataclass


@dataclass
class WeldParameters:
    process: str = "MIG"          # MIG or TIG
    current_a: float = 180.0      # amps
    voltage_v: float = 22.0       # volts
    wire_feed_m_min: float = 8.0  # metres / minute (MIG only)
    travel_speed_mm_s: float = 6.0
    material: str = "steel"
    thickness_mm: float = 5.0
    gas: str = "Ar/CO2 82/18"
    torch_angle_deg: float = 0.0  # 0 = torch perpendicular to seam
    wire_diameter_mm: float = 1.0  # MIG wire diameter (mm)
    work_angle_deg: float = 45.0   # torch work angle to the joint
    push_angle_deg: float = 12.0   # torch push angle along the seam
    stickout_mm: float = 15.0      # contact-tip-to-work distance

    def heat_input_kj_mm(self, arc_efficiency: float = 0.8) -> float:
        """Heat input in kJ/mm: V * I * efficiency / travel speed.

        Arc efficiency 0.8 is the usual textbook value for MIG/MAG.
        It is an estimate, not a welding handbook value — a welding
        engineer must validate real parameters before use.
        """
        return self.voltage_v * self.current_a * arc_efficiency / (
            self.travel_speed_mm_s * 1000.0)

    def deposition_kg_h(self, steel_density_g_cm3: float = 7.85) -> float:
        """Wire deposition rate in kg/h (MIG only, 0 for TIG).

        wire feed (m/min) * wire area (mm2) * density.
        """
        if self.process != "MIG":
            return 0.0
        import math
        area_mm2 = math.pi * (self.wire_diameter_mm / 2.0) ** 2
        # mm3/min * g/mm3 = g/min -> kg/h
        g_per_min = self.wire_feed_m_min * 1000.0 * area_mm2 * (steel_density_g_cm3 / 1000.0)
        return g_per_min * 60.0 / 1000.0

    def validate(self) -> None:
        """Raise ValueError for settings that make no sense.

        These are sanity ranges, NOT a welding handbook.
        Real values must be validated by a welding engineer
        for the actual material / joint before use on a real part.
        """
        if self.process not in ("MIG", "TIG"):
            raise ValueError(f"Unknown welding process: {self.process!r} (use MIG or TIG)")
        if not 20 <= self.current_a <= 400:
            raise ValueError(f"Current {self.current_a} A is outside 20-400 A")
        if not 10 <= self.voltage_v <= 40:
            raise ValueError(f"Voltage {self.voltage_v} V is outside 10-40 V")
        if self.process == "MIG" and not 1 <= self.wire_feed_m_min <= 20:
            raise ValueError(f"Wire feed {self.wire_feed_m_min} m/min is outside 1-20")
        if not 1 <= self.travel_speed_mm_s <= 20:
            raise ValueError(f"Travel speed {self.travel_speed_mm_s} mm/s is outside 1-20")
        if not 0.5 <= self.thickness_mm <= 25:
            raise ValueError(f"Thickness {self.thickness_mm} mm is outside 0.5-25 mm")

    @classmethod
    def recommended(cls, material: str = "steel", thickness_mm: float = 5.0,
                    process: str = "MIG") -> "WeldParameters":
        """Starting point only — validate before real welding.

        Very rough rule of thumb for steel, MIG, 5 mm plate.
        """
        # Scale current roughly with thickness; keep it simple and safe.
        current = max(80.0, min(280.0, 100.0 + thickness_mm * 16.0))
        return cls(process=process, material=material, thickness_mm=thickness_mm,
                   current_a=round(current), voltage_v=22.0,
                   wire_feed_m_min=8.0, travel_speed_mm_s=6.0)

    def to_dict(self) -> dict:
        return {
            "process": self.process,
            "current_a": self.current_a,
            "voltage_v": self.voltage_v,
            "wire_feed_m_min": self.wire_feed_m_min,
            "travel_speed_mm_s": self.travel_speed_mm_s,
            "material": self.material,
            "thickness_mm": self.thickness_mm,
            "gas": self.gas,
            "torch_angle_deg": self.torch_angle_deg,
            "wire_diameter_mm": self.wire_diameter_mm,
            "work_angle_deg": self.work_angle_deg,
            "push_angle_deg": self.push_angle_deg,
            "stickout_mm": self.stickout_mm,
        }
