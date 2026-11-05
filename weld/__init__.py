"""weld/ — torch control ONLY. No robot code here.

Exports the weld side of WeldOS:
  WeldParameters  — what to weld with
  TorchController — arc on / off, via a PowerSource
  SimulatedPowerSource — fake welder for Part 1 (no hardware)
"""
from weld.parameters import WeldParameters
from weld.power_source import PowerSource, SimulatedPowerSource
from weld.torch import TorchController

__all__ = ["WeldParameters", "TorchController", "PowerSource", "SimulatedPowerSource"]
