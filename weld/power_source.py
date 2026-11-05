"""Welding power source — weld/ ONLY. No robot code here.

The power source is the hardware that makes the arc. In Part 1
there is no hardware, so we use SimulatedPowerSource. In Part 2
a real driver (e.g. Modbus / digital I/O to a Fronius or similar)
will implement the same PowerSource interface, and TorchController
will not need to change.
"""
from abc import ABC, abstractmethod


class PowerSource(ABC):
    """Interface every power source must implement."""

    @abstractmethod
    def set_parameters(self, params) -> None:
        raise NotImplementedError

    @abstractmethod
    def arc_on(self) -> None:
        raise NotImplementedError

    @abstractmethod
    def arc_off(self) -> None:
        raise NotImplementedError

    @abstractmethod
    def is_arc_on(self) -> bool:
        raise NotImplementedError

    @abstractmethod
    def status(self) -> dict:
        raise NotImplementedError


class SimulatedPowerSource(PowerSource):
    """Fake welder for Part 1: records what it was told, arcs nothing.

    Lets you test the weld logic (and the coordinator in core/)
    with no hardware and no danger.
    """

    def __init__(self):
        self._arc_on = False
        self._params = None
        self.log: list[str] = []

    def set_parameters(self, params) -> None:
        params.validate()
        self._params = params
        self.log.append(f"set {params.process} {params.current_a}A {params.voltage_v}V")

    def arc_on(self) -> None:
        if self._params is None:
            raise RuntimeError("Cannot start arc: no weld parameters set")
        if self._arc_on:
            return
        self._arc_on = True
        self.log.append("arc ON")

    def arc_off(self) -> None:
        if not self._arc_on:
            return
        self._arc_on = False
        self.log.append("arc OFF")

    def is_arc_on(self) -> bool:
        return self._arc_on

    def status(self) -> dict:
        return {
            "arc_on": self._arc_on,
            "parameters": self._params.to_dict() if self._params else None,
            "simulated": True,
        }
