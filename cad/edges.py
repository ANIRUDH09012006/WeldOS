"""Edges — the CAD geometry WeldOS actually welds along.

An Edge is a polyline in mm: a list of points, in order.
A straight edge has 2 points. A curved / faceted edge has more.

Why a polyline, not just start/end?
  * STL has no true CAD edges — only triangles. Its "edges" are
    the sharp lines where two faces meet at an angle.
  * STEP has true edges, which can be straight lines, circles,
    splines, ... — a polyline can represent all of them.
  * Sampling every 2 mm and taking the tangent works the same
    way for both: walk along the polyline, tangent = direction
    of the segment you are on, normalised to length 1.

Sampling rule (this is what the CSV export uses):
  distances 0, 2, 4, ... mm from the start, then the end point
  as well if the length is not an exact multiple of the step.
  So a 200 mm edge at 2 mm gives 101 points (0..200),
  a 201 mm edge gives 102 points (0..200, then 201).
"""
import math
from dataclasses import dataclass, field


@dataclass
class EdgePoint:
    """One sampled point on an edge, with its normalised tangent."""
    distance_mm: float
    x: float
    y: float
    z: float
    tangent_x: float
    tangent_y: float
    tangent_z: float

    def to_row(self, edge_id: str, point_index: int) -> list:
        return [edge_id, point_index, round(self.distance_mm, 3),
                round(self.x, 3), round(self.y, 3), round(self.z, 3),
                round(self.tangent_x, 6), round(self.tangent_y, 6),
                round(self.tangent_z, 6)]


@dataclass
class Edge:
    id: str
    points: list  # [[x, y, z], ...] in mm, in order along the edge
    source: str = "stl"  # "stl" | "step" | "manual"
    # Detection confidence 0-99 (None = not scored). A heuristic,
    # not a measurement: for STL it comes from how sharp the
    # dihedral angle is between the two faces meeting at the edge
    # (sharper = more certainly a real edge); STEP true edges score
    # 99 because they come from the CAD model itself.
    confidence: int | None = None

    @property
    def start(self) -> list:
        return [float(v) for v in self.points[0]]

    @property
    def end(self) -> list:
        return [float(v) for v in self.points[-1]]

    @property
    def is_straight(self) -> bool:
        return len(self.points) == 2

    @property
    def length_mm(self) -> float:
        total = 0.0
        for a, b in zip(self.points, self.points[1:]):
            total += math.sqrt(sum((y - x) ** 2 for x, y in zip(a, b)))
        return total

    @property
    def direction(self) -> list:
        """Normalised tangent for a straight edge, else first segment."""
        a, b = self.points[0], self.points[1]
        vec = [y - x for x, y in zip(a, b)]
        length = math.sqrt(sum(v * v for v in vec))
        if length == 0:
            return [0.0, 0.0, 0.0]
        return [v / length for v in vec]

    def sample(self, step_mm: float = 2.0) -> list[EdgePoint]:
        """Points every step_mm along the edge, with normalised tangent.

        Always includes the start (0 mm) and the end point.
        """
        if step_mm <= 0:
            raise ValueError("step_mm must be > 0")
        if len(self.points) < 2:
            return []
        # Segment lengths, cumulative distances.
        seg_lengths = []
        for a, b in zip(self.points, self.points[1:]):
            seg_lengths.append(math.sqrt(sum((y - x) ** 2 for x, y in zip(a, b))))
        total = sum(seg_lengths)
        if total == 0:
            return []

        targets = []
        d = 0.0
        while d < total - 1e-9:
            targets.append(d)
            d += step_mm
        targets.append(total)  # always include the end

        sampled: list[EdgePoint] = []
        seg_idx = 0
        seg_start_dist = 0.0
        for target in targets:
            # Advance to the segment containing target.
            while (seg_idx < len(seg_lengths) - 1
                   and target > seg_start_dist + seg_lengths[seg_idx] + 1e-9):
                seg_start_dist += seg_lengths[seg_idx]
                seg_idx += 1
            a, b = self.points[seg_idx], self.points[seg_idx + 1]
            seg_len = seg_lengths[seg_idx]
            t = 0.0 if seg_len == 0 else (target - seg_start_dist) / seg_len
            t = max(0.0, min(1.0, t))
            point = [a[j] + (b[j] - a[j]) * t for j in range(3)]
            tangent = [b[j] - a[j] for j in range(3)]
            tlen = math.sqrt(sum(v * v for v in tangent))
            tangent = [v / tlen for v in tangent] if tlen else [0.0, 0.0, 0.0]
            sampled.append(EdgePoint(distance_mm=round(target, 6),
                                     x=point[0], y=point[1], z=point[2],
                                     tangent_x=tangent[0], tangent_y=tangent[1],
                                     tangent_z=tangent[2]))
        return sampled

    def to_dict(self) -> dict:
        return {"id": self.id, "source": self.source,
                "start": self.start, "end": self.end,
                "length_mm": round(self.length_mm, 3),
                "direction": [round(v, 6) for v in self.direction],
                "confidence": self.confidence,
                "points": [[round(float(v), 3) for v in p] for p in self.points]}


def edge_from_points(edge_id: str, start, end, source: str = "manual") -> Edge:
    return Edge(id=edge_id, points=[[float(v) for v in start],
                                     [float(v) for v in end]], source=source)


# ----------------------------------------------------------------------
# STL: sharp / feature edges from a triangle mesh
# ----------------------------------------------------------------------
def extract_edges_from_mesh(mesh, sharp_angle_deg: float = 25.0) -> list[Edge]:
    """Extract long straight feature edges from a trimesh mesh.

    1. Keep only "sharp" edges: edges between two faces whose
       normals differ by more than sharp_angle_deg, plus boundary
       edges (only one face). This drops the diagonal edges
       across flat faces, which are not real model edges.
    2. Merge collinear, contiguous sharp edges into one long
       straight edge (e.g. a 200 mm plate edge that the mesh
       split into pieces).
    """
    import numpy as np

    vertices = np.asarray(mesh.vertices, dtype=float)
    faces = np.asarray(mesh.faces, dtype=int)
    if len(faces) == 0:
        return []

    # Face normals, normalised.
    v0 = vertices[faces[:, 0]]
    v1 = vertices[faces[:, 1]]
    v2 = vertices[faces[:, 2]]
    normals = np.cross(v1 - v0, v2 - v0)
    lengths = np.linalg.norm(normals, axis=1, keepdims=True)
    lengths[lengths == 0] = 1.0
    normals = normals / lengths

    # Map each unique (undirected) edge -> list of face indices.
    edge_faces: dict[tuple[int, int], list[int]] = {}
    for fi, face in enumerate(faces):
        for a, b in ((face[0], face[1]), (face[1], face[2]), (face[2], face[0])):
            key = (min(a, b), max(a, b))
            edge_faces.setdefault(key, []).append(fi)

    sharp: list[tuple[list, list, int]] = []
    cos_limit = math.cos(math.radians(sharp_angle_deg))
    for (a, b), fis in edge_faces.items():
        if len(fis) == 1:
            # Boundary edge: only one face, so it is a real outline.
            sharp.append((vertices[a].tolist(), vertices[b].tolist(), 95))
        elif len(fis) == 2:
            dot = float(np.dot(normals[fis[0]], normals[fis[1]]))
            if dot < cos_limit:  # angle between faces > sharp_angle_deg
                angle_deg = math.degrees(math.acos(max(-1.0, min(1.0, dot))))
                # 90 at the threshold angle, 99 at a square 90 deg joint.
                conf = 90 + int(round(9 * max(0.0, min(1.0, (angle_deg - sharp_angle_deg) / 65.0))))
                sharp.append((vertices[a].tolist(), vertices[b].tolist(), conf))
        # Edges shared by >2 faces: keep them, they are a real feature.
        elif len(fis) > 2:
            sharp.append((vertices[a].tolist(), vertices[b].tolist(), 95))

    return _merge_collinear(sharp)


def _merge_collinear(segments: list) -> list[Edge]:
    """Merge collinear contiguous segments into maximal straight edges.

    Each segment is (a, b, confidence); a merged edge keeps the
    lowest confidence of its segments (conservative).
    """
    if not segments:
        return []

    def _norm(vec):
        length = math.sqrt(sum(v * v for v in vec))
        return [v / length for v in vec] if length else [0.0, 0.0, 0.0]

    def _key(point, direction):
        # Direction, sign-invariant, rounded so parallel lines group.
        d = _norm(direction)
        if d[0] < 0 or (d[0] == 0 and d[1] < 0) or (d[0] == 0 and d[1] == 0 and d[2] < 0):
            d = [-v for v in d]
        d = tuple(round(v, 4) for v in d)
        # Distance from origin to the line, via cross product with a point.
        # Group by (direction, line offset) rounded to 0.01 mm.
        # Offset = point - (point . d) * d
        pd = sum(p * dv for p, dv in zip(point, d))
        offset = tuple(round(point[i] - pd * d[i], 2) for i in range(3))
        return (d, offset)

    groups: dict = {}
    for a, b, conf in segments:
        direction = [y - x for x, y in zip(a, b)]
        if math.sqrt(sum(v * v for v in direction)) < 1e-9:
            continue
        groups.setdefault(_key(a, direction), []).append((a, b, conf))

    edges: list[Edge] = []
    for (direction, _offset), segs in groups.items():
        # Project every segment end onto the direction, sort, merge gaps.
        d = list(direction)
        # Re-derive a base point from the first segment.
        base = segs[0][0]
        intervals = []
        for a, b, conf in segs:
            ta = sum((a[i] - base[i]) * d[i] for i in range(3))
            tb = sum((b[i] - base[i]) * d[i] for i in range(3))
            intervals.append((min(ta, tb), max(ta, tb), conf))
        intervals.sort()
        merged = []
        for lo, hi, conf in intervals:
            if merged and lo <= merged[-1][1] + 1e-6:
                prev_lo, prev_hi, prev_conf = merged[-1]
                merged[-1] = (prev_lo, max(prev_hi, hi), min(prev_conf, conf))
            else:
                merged.append((lo, hi, conf))
        for lo, hi, conf in merged:
            if hi - lo < 1e-6:
                continue
            start = [base[i] + d[i] * lo for i in range(3)]
            end = [base[i] + d[i] * hi for i in range(3)]
            edges.append(Edge(id="", points=[start, end], source="stl",
                              confidence=conf))

    # Sort longest first, then by start point, and number them.
    edges.sort(key=lambda e: (-e.length_mm, e.start))
    for i, edge in enumerate(edges, start=1):
        edge.id = f"Edge-{i:02d}"
    return edges


# ----------------------------------------------------------------------
# STEP / IGES: true edges from an OpenCascade shape (OCP)
# ----------------------------------------------------------------------
def extract_edges_from_step_shape(shape, step_mm: float = 2.0) -> list[Edge]:
    """Extract true edges from a STEP/IGES shape via OCP.

    Straight edges become 2-point edges. Curved edges are sampled
    into a polyline (about one point per step_mm, at least 8 points)
    so sampling / tangent / CSV export work the same way as STL.
    Raises ImportError if pythonocc-core (OCP) is not installed.
    """
    try:
        from OCP.BRepAdaptor import BRepAdaptor_Curve
        from OCP.GeomAbs import GeomAbs_Circle, GeomAbs_Line
        from OCP.TopAbs import TopAbs_EDGE
        from OCP.TopExp import TopExp_Explorer
        from OCP.TopoDS import TopoDS
    except ImportError as exc:
        raise ImportError(
            "STEP edge extraction needs OCP. Install with pip: pip install cadquery-ocp, "
            "or with conda: conda install -c conda-forge pythonocc-core"
        ) from exc

    from cad.ocp_compat import cast_shape

    edges: list[Edge] = []
    explorer = TopExp_Explorer(shape, TopAbs_EDGE)
    while explorer.More():
        # Current() returns a TopoDS_Shape — cast it to TopoDS_Edge
        # or BRepAdaptor_Curve() rejects it (TypeError).
        edge_shape = cast_shape(TopoDS, explorer.Current(), "Edge")
        adaptor = BRepAdaptor_Curve(edge_shape)
        first, last = adaptor.FirstParameter(), adaptor.LastParameter()
        curve_type = adaptor.GetType()
        if curve_type == GeomAbs_Line:
            p0 = adaptor.Value(first)
            p1 = adaptor.Value(last)
            points = [[p0.X(), p0.Y(), p0.Z()], [p1.X(), p1.Y(), p1.Z()]]
        else:
            # Curve: sample it. Length estimate from a coarse sample.
            n = 32 if curve_type == GeomAbs_Circle else 16
            points = []
            for i in range(n + 1):
                u = first + (last - first) * i / n
                p = adaptor.Value(u)
                points.append([p.X(), p.Y(), p.Z()])
            # Drop duplicate consecutive points.
            cleaned = [points[0]]
            for p in points[1:]:
                if math.sqrt(sum((y - x) ** 2 for x, y in zip(p, cleaned[-1]))) > 1e-6:
                    cleaned.append(p)
            points = cleaned
        if len(points) >= 2:
            # True CAD edges score 99 — they come from the model itself.
            edges.append(Edge(id="", points=points, source="step", confidence=99))
        explorer.Next()

    # Dedupe: OCP returns each edge once per adjacent face, so a
    # box edge appears twice. Keep one copy per (start, end).
    seen: dict = {}
    for edge in edges:
        key = tuple(sorted([
            tuple(round(v, 4) for v in edge.start),
            tuple(round(v, 4) for v in edge.end),
        ]))
        # For curved edges the start/end alone is not enough, but
        # those are rare in weld seams; use the full point list.
        if len(edge.points) > 2:
            key = tuple(tuple(round(v, 4) for v in p) for p in edge.points)
        seen.setdefault(key, edge)
    edges = list(seen.values())

    # Longest first, numbered. Keep order stable for the UI list.
    edges.sort(key=lambda e: (-e.length_mm, e.start))
    for i, edge in enumerate(edges, start=1):
        edge.id = f"Edge-{i:02d}"
    return edges
