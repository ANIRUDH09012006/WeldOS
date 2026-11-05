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


def transform_point(point, translation=(0.0, 0.0, 0.0),
                    rotation_deg=(0.0, 0.0, 0.0)) -> list:
    """Move a point: rotate (X, then Y, then Z, in degrees) then translate.

    Used by the UI's Move model panel. Rotation is about the origin.
    Pure Python, no NumPy needed.
    """
    x, y, z = [float(v) for v in point]
    rx, ry, rz = [math.radians(v) for v in rotation_deg]
    # Rotate about X
    y, z = y * math.cos(rx) - z * math.sin(rx), y * math.sin(rx) + z * math.cos(rx)
    # Rotate about Y
    x, z = x * math.cos(ry) + z * math.sin(ry), -x * math.sin(ry) + z * math.cos(ry)
    # Rotate about Z
    x, y = x * math.cos(rz) - y * math.sin(rz), x * math.sin(rz) + y * math.cos(rz)
    return [x + translation[0], y + translation[1], z + translation[2]]


def transform_edge(edge, translation=(0.0, 0.0, 0.0),
                   rotation_deg=(0.0, 0.0, 0.0)):
    """Return a copy of an edge with every point transformed."""
    from cad.edges import Edge
    return Edge(id=edge.id,
                points=[transform_point(p, translation, rotation_deg)
                        for p in edge.points],
                source=edge.source)
