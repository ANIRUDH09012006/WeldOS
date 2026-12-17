"""Convert CAD data to something PyVista can actually draw.

BUG FOUND 2026-11-05 — this file is the fix:
  * `plotter.add_lines(edge.points)` crashed with
    "Input should be an array of point segments" because
    add_lines() needs a NumPy array, not a Python list.
    The crash happened inside open_cad(), after the mesh was
    cleared, so the user saw nothing and thought no CAD file
    had been uploaded.
  * `plotter.add_mesh(trimesh_mesh)` worked, but
    `plotter.add_mesh(OCP_shape)` for STEP does not — an OCP
    shape is not a mesh. STEP needs tessellation first.

So: loader.py returns plain vertices/faces (no PyVista object),
and this module turns them into a PyVista PolyData. The UI
only ever draws through here, and errors are raised, never
swallowed with `except: pass`.
"""
import numpy as np

# Measure-marker actor names (round 2, item 2). Named actors, so the
# UI can clear them with remove_actor() — plotter.clear() is never
# used in this app (it would wipe the model and the edges too).
MEASURE_MARKER_1 = "measure-marker-1"
MEASURE_MARKER_2 = "measure-marker-2"
MEASURE_LINE = "measure-line"
MEASURE_MARKER_NAMES = (MEASURE_MARKER_1, MEASURE_MARKER_2, MEASURE_LINE)
MEASURE_MARKER_COLOR = "#F97316"  # same orange as a selected edge
MEASURE_MARKER_SIZE = 12
MEASURE_LINE_WIDTH = 3


def draw_measure_marker(plotter, point, name=MEASURE_MARKER_1,
                        color=MEASURE_MARKER_COLOR,
                        point_size=MEASURE_MARKER_SIZE):
    """Draw a marker dot at a 3D point, as a named actor.

    ``point`` is [x, y, z] in mm. Replaces any marker already under
    ``name`` (remove + re-add), so calling it twice for point 1
    moves the marker instead of stacking actors. Uses add_points,
    like the TCP marker in ui/main_window.py.
    """
    coords = np.array([[float(point[0]), float(point[1]), float(point[2])]],
                      dtype=float)
    try:
        plotter.remove_actor(name)
    except Exception:
        pass
    plotter.add_points(coords, name=name, color=color,
                       point_size=point_size)


def draw_measure_line(plotter, point_a, point_b, name=MEASURE_LINE,
                      color=MEASURE_MARKER_COLOR, width=MEASURE_LINE_WIDTH):
    """Draw a line between two 3D points, as a named actor.

    Replaces any line already under ``name``. A degenerate line
    (both points the same) draws nothing and removes the old line.
    """
    try:
        plotter.remove_actor(name)
    except Exception:
        pass
    a = np.asarray(point_a, dtype=float)
    b = np.asarray(point_b, dtype=float)
    if np.allclose(a, b):
        return
    lines = np.array([a, b], dtype=float)
    plotter.add_lines(lines, name=name, color=color, width=width)


def clear_measure_markers(plotter):
    """Remove all measure markers / lines. Never calls plotter.clear().

    Called on Esc, on leaving Measure mode, and when the model is
    loaded / cleared (the markers belong to the old model's
    coordinates). Missing actors are ignored.
    """
    for name in MEASURE_MARKER_NAMES:
        try:
            plotter.remove_actor(name)
        except Exception:
            pass


def draw_measure_result(plotter, result):
    """Draw a cad.measure result dict (one call for the coordinator).

    * "vertex1": marker 1 only (any stale marker 2 / line cleared).
    * "vertex2": markers 1 + 2 and the line between them.
    * "edge": the edge's start->end line only (no vertex markers).
    * "none" / "edges": clears the markers (an "edges" result is a
      multi-edge list for a dialog, with no single line to draw).
    """
    kind = (result or {}).get("kind")
    clear_measure_markers(plotter)
    points = (result or {}).get("points_3d") or []
    if kind == "vertex1" and len(points) >= 1:
        draw_measure_marker(plotter, points[0], name=MEASURE_MARKER_1)
    elif kind == "vertex2" and len(points) >= 2:
        draw_measure_marker(plotter, points[0], name=MEASURE_MARKER_1)
        draw_measure_marker(plotter, points[1], name=MEASURE_MARKER_2)
        draw_measure_line(plotter, points[0], points[1])
    elif kind == "edge" and len(points) >= 2:
        draw_measure_line(plotter, points[0], points[1])


def trimesh_to_pyvista(mesh):
    """trimesh -> pyvista.PolyData. Raises a clear error if it fails."""
    import pyvista as pv

    vertices = np.asarray(mesh.vertices, dtype=float)
    faces = np.asarray(mesh.faces, dtype=int)
    if len(vertices) == 0 or len(faces) == 0:
        raise ValueError("Mesh has no vertices/faces to display")
    # PyVista face format: [3, i0, i1, i2, 3, i0, i1, i2, ...]
    pv_faces = np.hstack([np.full((len(faces), 1), 3), faces]).ravel()
    return pv.PolyData(vertices, pv_faces)


def vertices_faces_to_pyvista(vertices, faces):
    """Plain [[x,y,z], ...] / [[i0,i1,i2], ...] -> pyvista.PolyData."""
    import pyvista as pv

    vertices = np.asarray(vertices, dtype=float)
    faces = np.asarray(faces, dtype=int)
    pv_faces = np.hstack([np.full((len(faces), 1), 3), faces]).ravel()
    return pv.PolyData(vertices, pv_faces)


def edge_to_lines_array(edge) -> np.ndarray:
    """An Edge's points -> NumPy array add_lines() accepts.

    add_lines() needs an (N, 3) array with an even number of
    points, in segment pairs: [p0, p1, p1, p2, p2, p3, ...].
    A plain list of points crashes it — that was the bug.
    """
    points = np.asarray(edge.points, dtype=float)
    if len(points) < 2:
        return np.empty((0, 3))
    segments = []
    for a, b in zip(points, points[1:]):
        segments.append(a)
        segments.append(b)
    return np.array(segments, dtype=float)


def step_shape_to_vertices_faces(shape, deflection: float = 0.5):
    """Tessellate an OCP STEP/IGES shape into vertices/faces.

    Uses BRepMesh_IncrementalMesh. Returns (vertices, faces)
    as plain Python lists, so the loader stays PyVista-free.
    Raises ImportError if OCP is not installed.
    """
    try:
        from OCP.BRep import BRep_Tool
        from OCP.BRepMesh import BRepMesh_IncrementalMesh
        from OCP.TopAbs import TopAbs_FACE
        from OCP.TopExp import TopExp_Explorer
        from OCP.TopLoc import TopLoc_Location
        from OCP.TopoDS import TopoDS
    except ImportError as exc:
        raise ImportError(
            "STEP display needs OCP. Install with pip: pip install cadquery-ocp, "
            "or with conda: conda install -c conda-forge pythonocc-core"
        ) from exc

    BRepMesh_IncrementalMesh(shape, deflection, False, 0.2, True)
    vertices: list = []
    from cad.ocp_compat import cast_shape

    faces: list = []
    vertex_index: dict = {}

    def _add_vertex(p):
        key = (round(p.X(), 6), round(p.Y(), 6), round(p.Z(), 6))
        if key not in vertex_index:
            vertex_index[key] = len(vertices)
            vertices.append([p.X(), p.Y(), p.Z()])
        return vertex_index[key]

    explorer = TopExp_Explorer(shape, TopAbs_FACE)
    while explorer.More():
        face = cast_shape(TopoDS, explorer.Current(), "Face")
        location = TopLoc_Location()
        triangulation = BRep_Tool.Triangulation_s(face, location)
        if triangulation is not None:
            trsf = location.Transformation()
            # cadquery-ocp API: Node(i) / Triangle(i), 1-based.
            # pythonocc-core API: Nodes().Value(i) / Triangles().
            if hasattr(triangulation, "NbTriangles"):
                for i in range(1, triangulation.NbTriangles() + 1):
                    a, b, c = triangulation.Triangle(i).Get()
                    pa = triangulation.Node(a).Transformed(trsf)
                    pb = triangulation.Node(b).Transformed(trsf)
                    pc = triangulation.Node(c).Transformed(trsf)
                    faces.append([_add_vertex(pa), _add_vertex(pb), _add_vertex(pc)])
            else:
                nodes = triangulation.Nodes()
                triangles = triangulation.Triangles()
                for tri in triangles:
                    a, b, c = tri.Get()
                    pa = nodes.Value(a).Transformed(trsf)
                    pb = nodes.Value(b).Transformed(trsf)
                    pc = nodes.Value(c).Transformed(trsf)
                    faces.append([_add_vertex(pa), _add_vertex(pb), _add_vertex(pc)])
        explorer.Next()
    if not faces:
        raise ValueError("STEP shape produced no triangles — "
                         "try a smaller deflection or check the file")
    return vertices, faces
