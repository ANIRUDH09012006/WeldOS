"""Seam maths — pure Python (no NumPy needed here, so it is easy to test).

Points are [x, y, z] in millimetres.
"""
import math


def length_mm(start, end) -> float:
    return math.sqrt(sum((b - a) ** 2 for a, b in zip(start, end)))


def direction(start, end) -> list:
    """Unit vector from start to end. [0, 0, 0] if start == end."""
    vec = [b - a for a, b in zip(start, end)]
    length = math.sqrt(sum(v * v for v in vec))
    if length == 0:
        return [0.0, 0.0, 0.0]
    return [v / length for v in vec]
