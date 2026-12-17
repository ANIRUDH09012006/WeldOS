"""Faces — logical flat sides of a model, for face selection.

The user asked (2026-11-10): "add a feature where i select a face
and surrounding edges are selected itself." Clicking a face must
select all of that face's boundary / surrounding edges.

What a "face" is here:
  The loaded model only gives triangulated display faces
  (``display_vertices`` / ``display_faces`` from ``cad/loader.py``).
  A logical face groups the triangles that form one flat side:
  triangles that share an edge AND whose normals point the same
  way (within ``coplanar_angle_deg``) belong to the same face.
  A box triangulated into 12 triangles gives 6 faces; the
  diagonal across each square side is not a sharp edge, so it
  never becomes a boundary edge.

  STL has no real faces — only triangles — so the grouping above
  is all STL gets. It works: flat sides group together, curved
  surfaces split into patches wherever the facet angle exceeds
  the coplanar tolerance. STEP has real faces in the OCP shape,
  so :func:`build_faces_from_step_shape` also exists: it reads
  the face -> edge topology straight from OpenCascade, which is
  exact (including curved faces such as cylinders, which the
  mesh grouping can only approximate as facet patches).

Which function the UI wires up:
  * Screen picking needs triangle indices, so the UI uses the
    mesh path: :func:`build_faces` on the loader result, then
    :func:`project_faces_to_screen` once per frame, then
    :func:`pick_face_on_screen` on a click / hover.
  * :func:`build_faces_from_step_shape` returns faces with exact
    STEP edge lists but no triangle indices, so it cannot be
    screen-picked directly; it is for exact edge lists (e.g. a
    face list in the Browser, or curved faces).

Edge identity matches ``cad/edges.py``: ``Face.boundary_edge_ids``
holds ``Edge.id`` values (``"Edge-01"`` ...), so the UI can sync
selection with the Edges list / Browser exactly like edge clicks
do. Multi-select adds to the existing selection — the UI does
that; this module only answers "which edges surround this face".

Pure logic: no Qt, no VTK, no PyVista picking (never reintroduce
``enable_point_picking`` — see cad/picking.py for why it broke
edge selection). OCP is imported lazily inside
:func:`build_faces_from_step_shape` only.
"""
import math
from dataclasses import dataclass, field


# ----------------------------------------------------------------------
# Data
# ----------------------------------------------------------------------
@dataclass
class Face:
    """One logical face of the model.

    ``triangle_indices`` are indices into ``display_faces`` (empty
    for STEP faces from :func:`build_faces_from_step_shape`, which
    have no display triangles). ``boundary_edge_ids`` are
    ``Edge.id`` values of the sharp edges bounding this face.
    """
    id: str
    triangle_indices: list[int]
    normal: list[float]  # unit normal (area-weighted average)
    centroid: list[float]
    area_mm2: float
    boundary_edge_ids: list[str]
    source: str = "mesh"  # "mesh" | "step"


@dataclass
class FaceSet:
    """All faces of a model, with lookups the UI needs."""
    faces: list[Face] = field(default_factory=list)

    def __post_init__(self):
        self._by_id = {f.id: f for f in self.faces}
        self._by_triangle: dict[int, Face] = {}
        for f in self.faces:
            for ti in f.triangle_indices:
                self._by_triangle[ti] = f

    def face_by_id(self, face_id: str) -> Face | None:
        """The face with this id, or None."""
        return self._by_id.get(face_id)

    def face_for_triangle(self, triangle_index: int) -> Face | None:
        """The face a display triangle belongs to, or None
        (degenerate triangles belong to no face)."""
        return self._by_triangle.get(triangle_index)

    def edges_for_face(self, face_id: str) -> list[str]:
        """Edge ids surrounding a face — the API the UI calls on
        a face click. Returns [] for an unknown face id."""
        face = self._by_id.get(face_id)
        return list(face.boundary_edge_ids) if face is not None else []


# ----------------------------------------------------------------------
# Small 3D helpers (pure Python, like cad/geometry.py)
# ----------------------------------------------------------------------
def _sub(a, b):
    return [a[i] - b[i] for i in range(3)]


def _dot(a, b):
    return sum(x * y for x, y in zip(a, b))


def _cross(a, b):
    return [a[1] * b[2] - a[2] * b[1],
            a[2] * b[0] - a[0] * b[2],
            a[0] * b[1] - a[1] * b[0]]


def _length(a):
    return math.sqrt(sum(v * v for v in a))


def _unit(a):
    length = _length(a)
    return [v / length for v in a] if length > 0 else [0.0, 0.0, 0.0]


def _dist3(a, b):
    return _length(_sub(a, b))


def _triangle_normal_area(a, b, c):
    """(unit normal, area) of triangle ABC. Zero area if degenerate."""
    normal = _cross(_sub(b, a), _sub(c, a))
    length = _length(normal)
    if length == 0:
        return [0.0, 0.0, 0.0], 0.0
    return [v / length for v in normal], length / 2.0


def _point_segment_dist_3d(p, a, b) -> float:
    """Distance (mm) from point P to segment AB."""
    vx, vy, vz = _sub(b, a)
    wx, wy, wz = _sub(p, a)
    seg_len2 = vx * vx + vy * vy + vz * vz
    t = 0.0 if seg_len2 == 0 else max(
        0.0, min(1.0, (wx * vx + wy * vy + wz * vz) / seg_len2))
    closest = [a[i] + (b[i] - a[i]) * t for i in range(3)]
    return _dist3(p, closest)


def _edge_sort_key(edge_id: str):
    """Sort "Edge-02" before "Edge-10" (numeric, not lexical)."""
    try:
        return (0, int(str(edge_id).rsplit("-", 1)[1]))
    except (ValueError, IndexError):
        return (1, str(edge_id))


# ----------------------------------------------------------------------
# Mesh path: group triangulated display faces into logical faces
# ----------------------------------------------------------------------
def build_faces(vertices, display_faces, edges,
                sharp_angle_deg: float = 25.0,
                coplanar_angle_deg: float = 5.0,
                edge_match_tol_mm: float = 0.5) -> FaceSet:
    """Group triangulated display faces into logical faces.

    ``vertices`` / ``display_faces`` are the loader's
    ``display_vertices`` / ``display_faces``; ``edges`` is the
    loader's ``Edge`` list (``Edge.id`` is what ends up in
    ``Face.boundary_edge_ids``).

    * Triangles sharing an edge whose normals differ by at most
      ``coplanar_angle_deg`` group into one face. The diagonal
      across a flat side has identical normals on both sides, so
      it groups; a real corner (90 deg) does not.
    * A mesh edge bounds a face when it is sharp — the angle
      between its two triangles exceeds ``sharp_angle_deg`` (the
      same threshold ``cad/edges.py`` uses), or it has only one
      triangle (a mesh boundary) — and at least one neighbouring
      triangle belongs to that face while another does not.
    * A sharp mesh edge maps to an ``Edge`` when both its
      endpoints lie within ``edge_match_tol_mm`` of that edge's
      polyline. STL merged edges need this: a 200 mm plate edge
      is one ``Edge`` object but several mesh segments. The
      default 0.5 mm also covers the chordal error of STEP
      curved edges, whose OCP polylines sample a circle in 32
      pieces (error ~0.005 x radius). Distinct parallel features
      closer together than the tolerance could false-match;
      lower the tolerance for very small parts.

    Degenerate (zero-area) triangles belong to no face.
    Faces are numbered largest first: ``Face-01`` is the biggest.
    """
    verts = [[float(v) for v in p] for p in vertices]
    tris = [[int(i) for i in f] for f in display_faces]

    # Per-triangle unit normals and areas.
    normals, areas = [], []
    for a, b, c in tris:
        normal, area = _triangle_normal_area(verts[a], verts[b], verts[c])
        normals.append(normal)
        areas.append(area)
    live = [area > 0 for area in areas]  # degenerate triangles: no face

    # Mesh edge (undirected vertex pair) -> adjacent triangle indices.
    edge_tris: dict[tuple[int, int], list[int]] = {}
    for ti, (a, b, c) in enumerate(tris):
        for u, v in ((a, b), (b, c), (c, a)):
            edge_tris.setdefault((min(u, v), max(u, v)), []).append(ti)

    # Union-find: merge adjacent triangles that are coplanar.
    parent = list(range(len(tris)))

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(x, y):
        rx, ry = find(x), find(y)
        if rx != ry:
            parent[rx] = ry

    cos_coplanar = math.cos(math.radians(coplanar_angle_deg))
    for tis in edge_tris.values():
        for i in range(len(tis)):
            for j in range(i + 1, len(tis)):
                ti, tj = tis[i], tis[j]
                if not (live[ti] and live[tj]):
                    continue
                if _dot(normals[ti], normals[tj]) >= cos_coplanar:
                    union(ti, tj)

    groups: dict[int, list[int]] = {}
    for ti in range(len(tris)):
        if not live[ti]:
            continue
        groups.setdefault(find(ti), []).append(ti)

    # Which sharp mesh edges belong to which Edge objects.
    cos_sharp = math.cos(math.radians(sharp_angle_deg))
    mesh_edge_ids: dict[tuple[int, int], list[str]] = {}
    for key, tis in edge_tris.items():
        if not all(live[ti] for ti in tis):
            continue  # touches a degenerate triangle: ignore it
        if len(tis) == 1:
            sharp = True  # mesh boundary: a real outline
        elif len(tis) == 2:
            sharp = _dot(normals[tis[0]], normals[tis[1]]) < cos_sharp
        else:
            sharp = True  # non-manifold: keep it, it is a real feature
        if not sharp:
            continue
        a, b = key
        ids = [e.id for e in edges
               if _segment_matches_edge(verts[a], verts[b], e,
                                        edge_match_tol_mm)]
        if ids:
            mesh_edge_ids[key] = ids

    # A sharp mesh edge bounds every face it touches, unless all
    # its triangles are in one face (interior to that face — only
    # possible if coplanar_angle_deg > sharp_angle_deg).
    face_of = {ti: root for root, members in groups.items()
               for ti in members}
    boundary: dict[int, set[str]] = {root: set() for root in groups}
    for key, ids in mesh_edge_ids.items():
        roots = {face_of[ti] for ti in edge_tris[key] if ti in face_of}
        if len(edge_tris[key]) == 1 or len(roots) > 1:
            for root in roots:
                boundary[root].update(ids)

    faces: list[Face] = []
    for root, members in groups.items():
        total_area = sum(areas[ti] for ti in members)
        normal = [0.0, 0.0, 0.0]
        centroid = [0.0, 0.0, 0.0]
        for ti in members:
            a, b, c = tris[ti]
            weight = areas[ti]
            for k in range(3):
                normal[k] += normals[ti][k] * weight
                centroid[k] += (verts[a][k] + verts[b][k] + verts[c][k]) / 3.0 * weight
        faces.append(Face(
            id="",
            triangle_indices=sorted(members),
            normal=_unit(normal),
            centroid=[v / total_area for v in centroid],
            area_mm2=total_area,
            boundary_edge_ids=sorted(boundary[root], key=_edge_sort_key),
            source="mesh",
        ))

    # Largest first, then by centroid, for stable numbering.
    faces.sort(key=lambda f: (-f.area_mm2, f.centroid))
    for i, face in enumerate(faces, start=1):
        face.id = f"Face-{i:02d}"
    return FaceSet(faces)


def _segment_matches_edge(a, b, edge, tol_mm: float) -> bool:
    """True when mesh segment AB lies on an Edge's polyline.

    Both endpoints must be within ``tol_mm`` of the polyline.
    Orientation does not matter; a merged STL edge is one
    polyline covering several mesh segments.
    """
    points = edge.points
    if len(points) < 2:
        return False
    return (_point_near_polyline(a, points, tol_mm)
            and _point_near_polyline(b, points, tol_mm))


def _point_near_polyline(p, points, tol_mm: float) -> bool:
    for a, b in zip(points, points[1:]):
        if _point_segment_dist_3d(p, a, b) <= tol_mm:
            return True
    return False


# ----------------------------------------------------------------------
# STEP path: real faces from the OCP shape
# ----------------------------------------------------------------------
def build_faces_from_step_shape(shape, edges) -> FaceSet:
    """Faces straight from a STEP/IGES shape via OCP topology.

    Each ``TopoDS_Face`` becomes one ``Face`` with the exact
    edges OpenCascade says bound it — including curved faces
    (a cylinder is one face bounded by its two rim circles),
    which the mesh grouping can only approximate as patches.

    The returned faces have no ``triangle_indices`` (the display
    mesh is not re-tessellated here), so they cannot be
    screen-picked with :func:`pick_face_on_screen`; use the mesh
    path for picking and this path for exact STEP edge lists.
    Raises ImportError if OCP is not installed.
    """
    try:
        from OCP.BRepAdaptor import BRepAdaptor_Curve, BRepAdaptor_Surface
        from OCP.BRepGProp import BRepGProp
        from OCP.GeomAbs import GeomAbs_Circle, GeomAbs_Line, GeomAbs_Plane
        from OCP.GProp import GProp_GProps
        from OCP.TopAbs import TopAbs_EDGE, TopAbs_FACE, TopAbs_REVERSED
        from OCP.TopExp import TopExp_Explorer
        from OCP.TopoDS import TopoDS
    except ImportError as exc:
        raise ImportError(
            "STEP face extraction needs OCP. Install with pip: pip install cadquery-ocp, "
            "or with conda: conda install -c conda-forge pythonocc-core"
        ) from exc

    from cad.ocp_compat import cast_shape

    # Lookup: same keys cad/edges.py uses to dedupe STEP edges, so
    # an OCP edge finds its Edge object exactly. Multi-point
    # (curved) keys are stored in both directions — a face can
    # hold an edge reversed relative to the top-level explorer.
    by_key: dict = {}
    for edge in edges:
        for key in _edge_lookup_keys(edge):
            by_key.setdefault(key, edge)

    faces: list[Face] = []
    explorer = TopExp_Explorer(shape, TopAbs_FACE)
    while explorer.More():
        face_shape = cast_shape(TopoDS, explorer.Current(), "Face")
        props = GProp_GProps()
        BRepGProp.SurfaceProperties_s(face_shape, props)
        com = props.CentreOfMass()
        centroid = [com.X(), com.Y(), com.Z()]
        normal = _ocp_face_normal(face_shape)
        if face_shape.Orientation() == TopAbs_REVERSED:
            normal = [-v for v in normal]

        edge_ids: set[str] = set()
        edge_explorer = TopExp_Explorer(face_shape, TopAbs_EDGE)
        while edge_explorer.More():
            edge_shape = cast_shape(TopoDS, edge_explorer.Current(), "Edge")
            key = _ocp_edge_key(edge_shape, GeomAbs_Line, GeomAbs_Circle)
            edge = by_key.get(key)
            if edge is not None:
                edge_ids.add(edge.id)
            edge_explorer.Next()

        faces.append(Face(
            id="",
            triangle_indices=[],
            normal=normal,
            centroid=centroid,
            area_mm2=props.Mass(),
            boundary_edge_ids=sorted(edge_ids, key=_edge_sort_key),
            source="step",
        ))
        explorer.Next()

    faces.sort(key=lambda f: (-f.area_mm2, f.centroid))
    for i, face in enumerate(faces, start=1):
        face.id = f"Face-{i:02d}"
    return FaceSet(faces)


def _edge_lookup_keys(edge):
    """Dedupe keys for an Edge, mirroring cad/edges.py.

    Straight edges: sorted (start, end). Curved edges: the full
    polyline, in both directions (an OCP face may hold the edge
    reversed).
    """
    points = [[float(v) for v in p] for p in edge.points]
    if len(points) > 2:
        forward = tuple(tuple(round(v, 4) for v in p) for p in points)
        return (forward, tuple(reversed(forward)))
    return (tuple(sorted([
        tuple(round(v, 4) for v in edge.start),
        tuple(round(v, 4) for v in edge.end),
    ])),)


def _ocp_edge_key(edge_shape, GeomAbs_Line, GeomAbs_Circle):
    """The dedupe key of one OCP edge, sampled exactly the way
    cad/edges.py samples it (32 points for a circle, 16 otherwise)."""
    from OCP.BRepAdaptor import BRepAdaptor_Curve

    adaptor = BRepAdaptor_Curve(edge_shape)
    first, last = adaptor.FirstParameter(), adaptor.LastParameter()
    if adaptor.GetType() == GeomAbs_Line:
        p0 = adaptor.Value(first)
        p1 = adaptor.Value(last)
        points = [[p0.X(), p0.Y(), p0.Z()], [p1.X(), p1.Y(), p1.Z()]]
    else:
        n = 32 if adaptor.GetType() == GeomAbs_Circle else 16
        points = []
        for i in range(n + 1):
            p = adaptor.Value(first + (last - first) * i / n)
            points.append([p.X(), p.Y(), p.Z()])
        cleaned = [points[0]]
        for p in points[1:]:
            if _dist3(p, cleaned[-1]) > 1e-6:
                cleaned.append(p)
        points = cleaned
    if len(points) > 2:
        return tuple(tuple(round(v, 4) for v in p) for p in points)
    return tuple(sorted([
        tuple(round(v, 4) for v in points[0]),
        tuple(round(v, 4) for v in points[1]),
    ]))


def _ocp_face_normal(face_shape):
    """Unit normal of an OCP face: the plane normal for planar
    faces, else the surface normal at the middle of its UV range."""
    from OCP.BRepAdaptor import BRepAdaptor_Surface
    from OCP.GeomAbs import GeomAbs_Plane
    from OCP.gp import gp_Pnt, gp_Vec

    adaptor = BRepAdaptor_Surface(face_shape)
    if adaptor.GetType() == GeomAbs_Plane:
        direction = adaptor.Plane().Axis().Direction()
        return _unit([direction.X(), direction.Y(), direction.Z()])
    u = (adaptor.FirstUParameter() + adaptor.LastUParameter()) / 2.0
    v = (adaptor.FirstVParameter() + adaptor.LastVParameter()) / 2.0
    pnt, du, dv = gp_Pnt(), gp_Vec(), gp_Vec()
    adaptor.D1(u, v, pnt, du, dv)
    return _unit(_cross([du.X(), du.Y(), du.Z()],
                        [dv.X(), dv.Y(), dv.Z()]))


# ----------------------------------------------------------------------
# Screen-space face picking (same principle as cad/picking.py)
# ----------------------------------------------------------------------
def project_faces_to_screen(renderer, vertices, display_faces, faces,
                            display_height_px):
    """Project every face's triangles to screen pixels.

    ``faces`` is a ``FaceSet`` or a list of ``Face``. Returns a
    list of ``(face, [((sx, sy, depth), (sx, sy, depth),
    (sx, sy, depth)), ...])`` — one projected triangle per display
    triangle of the face. Triangles with a vertex behind the
    camera are dropped. ``(sx, sy)`` are Qt pixels (origin
    top-left, y down), ``depth`` is the VTK display depth
    (0 = nearest the camera). The UI calls this once per frame
    and passes the result to :func:`pick_face_on_screen`.
    """
    from cad.picking import project_point_to_screen

    face_list = faces.faces if isinstance(faces, FaceSet) else list(faces)
    out = []
    for face in face_list:
        projected = []
        for ti in face.triangle_indices:
            pts = []
            for vi in display_faces[ti]:
                v = vertices[vi]
                p = project_point_to_screen(
                    renderer, float(v[0]), float(v[1]), float(v[2]),
                    display_height_px)
                if p is None:
                    break
                pts.append(p)
            if len(pts) == 3:
                projected.append((pts[0], pts[1], pts[2]))
        out.append((face, projected))
    return out


def pick_face_on_screen(face_screens, x, y):
    """The face under screen point (x, y).

    ``face_screens`` is the list :func:`project_faces_to_screen`
    returns: ``(face, [projected triangles])`` with each triangle
    ``((sx, sy, depth), x3)`` in Qt pixels (origin top-left).
    Triangles given as 2-tuples are treated as depth 0.

    Returns ``(face, depth)`` or ``(None, None)`` when the click
    is outside every face. When faces overlap on screen, the
    FRONT-MOST face wins (smallest depth at the click point) —
    the one the user actually sees — same rule as edge picking.
    """
    best = None  # (depth, face)
    for face, tris in face_screens:
        for tri in tris:
            if len(tri) != 3:
                continue
            (ax, ay, az), (bx, by, bz), (cx, cy, cz) = (
                (p[0], p[1], p[2] if len(p) > 2 else 0.0) for p in tri)
            weights = _point_in_triangle_2d(x, y, ax, ay, bx, by, cx, cy)
            if weights is None:
                continue
            depth = (weights[0] * az + weights[1] * bz + weights[2] * cz)
            if best is None or depth < best[0]:
                best = (depth, face)
    if best is None:
        return None, None
    return best[1], best[0]


def _point_in_triangle_2d(px, py, ax, ay, bx, by, cx, cy):
    """Barycentric weights if P is inside triangle ABC (edges
    count as inside), else None. Degenerate triangles return None."""
    denom = (by - cy) * (ax - cx) + (cx - bx) * (ay - cy)
    if abs(denom) < 1e-12:
        return None
    w0 = ((by - cy) * (px - cx) + (cx - bx) * (py - cy)) / denom
    w1 = ((cy - ay) * (px - cx) + (ax - cx) * (py - cy)) / denom
    w2 = 1.0 - w0 - w1
    if w0 < -1e-9 or w1 < -1e-9 or w2 < -1e-9:
        return None
    return (w0, w1, w2)
