"""Torch control — weld/ ONLY. No robot code here.

TorchController is the only thing in weld/ that talks to a
power source. It does NOT know where the robot is, what joint
it is on, or what a trajectory is. It only knows: weld settings,
arc on, arc off.
"""
from weld.parameters import WeldParameters
from weld.power_source import PowerSource, SimulatedPowerSource


class TorchController:
    """Controls the welding torch through a PowerSource."""

    def __init__(self, power_source: PowerSource | None = None):
        self.power_source = power_source or SimulatedPowerSource()
        self.parameters: WeldParameters | None = None

    def set_parameters(self, params: WeldParameters) -> None:
        params.validate()
        self.parameters = params
        self.power_source.set_parameters(params)

    def arc_on(self) -> None:
        if self.parameters is None:
            raise RuntimeError("Cannot start arc: set weld parameters first")
        self.power_source.arc_on()

    def arc_off(self) -> None:
        self.power_source.arc_off()

    @property
    def is_arc_on(self) -> bool:
        return self.power_source.is_arc_on()

    def status(self) -> dict:
        return {
            "arc_on": self.is_arc_on,
            "parameters": self.parameters.to_dict() if self.parameters else None,
            "power_source": self.power_source.status(),
        }
