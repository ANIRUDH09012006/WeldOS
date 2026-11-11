"""Measure mode — two-point distance and edge length (round 2, item 2).

Pure logic: no Qt, no VTK, no PySide. The coordinator (ui/main_window.py)
owns the ribbon button, the viewport clicks and the drawing; this module
decides WHAT a click means and WHAT to show, and cad/view.py owns HOW
the markers are drawn (named PyVista actors).

Replaces the old behaviour (``_measure_selected`` showed the lengths of
already-selected edges in a dialog). The new mode, per the brief:

  * Click a VERTEX (an edge start/end point — for a curved edge, any
    polyline point — within screen tolerance) to place point 1, click
    a second vertex to place point 2, and the 3D distance between them
    is shown. Clicking a third vertex starts a new measurement.
  * Click on a LINE / EDGE (not near a vertex) instead: that edge's
    length (``edge.length_mm``) is shown and the edge is highlighted.
  * Esc (or clicking Measure again) exits Measure mode and clears the
    markers; returning to Pick Edge restores normal selection.

Screen-space picking, same approach as cad/picking.py: edges are
projected to display pixels first (the UI does that with
``project_edges_to_screen`` / ``MainWindow._project_edges``), then
everything here is decided in pixels. Tolerance is in pixels — what
the user actually sees — not in mm, which changes with zoom. Vertex
tolerance is the same 12 px spirit as ``HOVER_TOLERANCE_PX``: a vertex
within 12 px of the click counts as "on" that vertex, and a vertex
always wins over an edge when both are within tolerance, so clicking
near a corner measures from the corner, not from the middle of the
edge. Clicking mid-span (further than 12 px from either end) returns
the edge, not a vertex.

WIRING API — for the coordinator (ui/main_window.py)
-----------------------------------------------------
Keep one ``MeasureState`` per MainWindow (e.g. ``self._measure =
MeasureState()``) and one toggle button (see below for the exact steps).

    from cad.measure import MeasureState, MEASURE_HINT
    from cad.view import (clear_measure_markers, draw_measure_marker,
                          draw_measure_line, draw_measure_result)

    state = MeasureState()  # tolerance_px defaults to 12.0

    kind, result = state.click(screen_x, screen_y, projected_edges)
    #   projected_edges: the UI's _project_edges() output —
    #   [(edge, [(sx, sy, depth), ...]), ...] in Qt coords
    #   (origin top-left, y down), exactly as pick_edge_on_screen
    #   takes. screen_x / screen_y are the click converted with
    #   _qt_to_display(), as _pick_at() already does.
    #   kind is one of "vertex1" | "vertex2" | "edge" | "none".
    #   result is a dict (see "Result dict" below).
    #
    #   * "vertex1": draw marker 1 at result["points_3d"][0]
    #     (draw_measure_marker(plotter, point, MEASURE_MARKER_1));
    #     show result["display"] in the status bar + pick label.
    #   * "vertex2": draw marker 2 + a line between the two points
    #     (draw_measure_result(plotter, result) does all three in
    #     one call); show result["display"] the same way. The
    #     result stays on screen until the next measurement.
    #   * "edge": highlight the edge (reuse _apply_edge_style /
    #     _toggle_edge-style orange styling, or _set_hover_edge),
    #     draw its line (draw_measure_result handles it: it draws
    #     the edge's start->end line, no vertex markers), and show
    #     result["display"].
    #   * "none": show result["display"] (nothing under the click)
    #     and draw nothing; do NOT clear an in-progress point 1 —
    #     a missed click must not lose the first vertex.
    #
    # Esc / toggling Measure off / switching mode:
    #   state.esc()            # clears point 1 / point 2 / last result
    #   clear_measure_markers(plotter)   # removes the named actors
    #   # also clear any edge highlight applied for an "edge" result
    #   # and restore the status bar to _default_status().
    #
    # Context menu "Measure Selected Edge" (already-selected edge):
    #   result = state.measure_edge(edge)   # NOT click()
    #   # measure_edge() clears any pending vertex measurement, so a
    #   # later viewport click starts fresh. Draw it with
    #   # draw_measure_result(plotter, result) and show
    #   # result["display"] in a dialog / the status bar, as before.
    #   # For several selected edges at once there is
    #   # measure_selected_edges(edges) -> {"kind": "edges", ...}
    #   # with per-edge lengths and a total, for the old dialog text.

Result dict — every result carries these keys:
    kind:         "vertex1" | "vertex2" | "edge" | "edges" | "none"
    points_3d:    [[x, y, z], ...] — 1 point for vertex1, 2 for
                  vertex2 / edge (its start/end), [] for none.
    distance_mm:  float for vertex2 (the two-point distance),
                  else None.
    edge_id:      str for edge, else None.
    length_mm:    float for edge / edges (total for "edges"),
                  else None.
    display:      one ready-to-show string, e.g.
                  "Distance: 200.0 mm" or "Edge-01: 200.0 mm".
                  The status bar, the pick label and any dialog all
                  show this same string, so the number cannot drift
                  between them.

Ribbon / mode wiring the coordinator must do (not in this module):
  * "Measure" in the CAD ribbon Inspect group becomes a CHECKABLE
    toggle button (``_ribbon_button(..., checkable=True)``), stored
    e.g. as ``self.measure_button``. Its slot calls a new
    ``_set_measure_mode(on)``.
  * ``_set_measure_mode(True)``: sets ``self._measure_mode = True``,
    turns Pick Edge / Pick Face OFF (uncheck select_button /
    face_button, set ``_pick_mode = "edge"``, clear hover), and
    shows MEASURE_HINT in the status bar. Entering Measure mode
    with edges already selected does NOT open the old dialog —
    entering the mode IS the behaviour.
  * ``_set_measure_mode(False)``: calls ``state.esc()``,
    ``clear_measure_markers(plotter)``, clears any edge highlight,
    restores the default status text, and (if returning to Pick
    Edge) re-checks Pick Edge / restores normal selection.
  * ``_set_select_mode`` / ``_set_face_mode`` must turn Measure off
    first (call ``_set_measure_mode(False)``) so the three modes
    are mutually exclusive.
  * Viewport clicks: in the click handler (where ``_pick_at`` is
    called today), if ``_measure_mode`` is on, route the click to
    ``state.click()`` instead of ``_pick_at`` — and do NOT toggle
    edge selection. Plain left-drag must still do nothing in
    Measure mode (the existing ViewportInteraction gate already
    swallows it); Ctrl-drag still orbits/pans.
  * Esc: add a QShortcut / key handler that calls
    ``_set_measure_mode(False)`` when Measure mode is on. The
    "M" shortcut (currently bound to the old ``_measure_selected``)
    should toggle Measure mode instead.
  * The Tools menu "Measure  M" and the context-menu
    "Measure Selected Edge" entries: the Tools entry toggles the
    mode (same slot as the ribbon button); the context-menu entry
    keeps measuring the already-selected edge via
    ``state.measure_edge(edge)`` (see above) and must NOT enter
    the mode. The old ``_measure_selected`` dialog (lengths of
    already-selected edges) is deleted with the mode replacement.
  * On model load / clear / ``_redraw_edges``: call
    ``state.esc()`` + ``clear_measure_markers(plotter)`` — the
    markers belong to the old model's coordinates. (``_redraw_edges``
    removes named actors by name; add the measure names there too,
    or call clear_measure_markers() from it.)

Vertex mapping caveat: ``projected_edges`` points are matched to
``edge.points`` by position in the list. ``project_edges_to_screen``
drops points behind the camera, so an edge with a point behind the
camera has fewer projected points than 3D points and its vertices
are NOT offered (returning a wrong 3D point would be worse than
returning none); its visible segment still picks as an edge. In
practice every fully-visible edge maps 1:1. A projected point may
also be ``None`` (placeholder for a behind-camera point) — that
vertex is skipped, the others still work.
"""
import math

from cad.picking import HOVER_TOLERANCE_PX, pick_edge_on_screen

# How close the cursor must be to a vertex on screen (pixels) for a
# click to count as "on" that vertex. Same 12 px spirit as edge
# picking (HOVER_TOLERANCE_PX) — one tolerance for the whole viewport,
# so a click that highlights an edge also lands on its corner.
VERTEX_TOLERANCE_PX = HOVER_TOLERANCE_PX

MEASURE_HINT = ("Measure: click two vertices, or click an edge for "
                "its length — Esc to exit")


# ----------------------------------------------------------------------
# Pure geometry helpers (unit-tested directly)
# ----------------------------------------------------------------------
def distance_between(point_a, point_b) -> float:
    """3D distance (mm) between two [x, y, z] points."""
    return math.sqrt(sum((float(b) - float(a)) ** 2
                         for a, b in zip(point_a, point_b)))


def edge_length(edge) -> float:
    """Length (mm) of an edge: its length_mm, or the polyline length.

    ``edge.length_mm`` is the source of truth (cad.edges.Edge); the
    fallback covers duck-typed edges in tests / other callers that
    only carry ``points``.
    """
    length = getattr(edge, "length_mm", None)
    if length is not None:
        return float(length)
    points = getattr(edge, "points", []) or []
    total = 0.0
    for a, b in zip(points, points[1:]):
        total += distance_between(a, b)
    return total


def nearest_vertex_on_screen(edge_screens, x, y,
                             tolerance_px=VERTEX_TOLERANCE_PX):
    """Nearest edge vertex to screen point (x, y).

    ``edge_screens`` is ``[(edge, [(sx, sy, depth), ...]), ...]``
    in Qt coords (origin top-left, y down), as produced by
    ``project_edges_to_screen`` / ``MainWindow._project_edges``.
    Projected points are matched to ``edge.points`` by position,
    so an edge whose projected list is shorter than its point list
    (a point behind the camera was dropped) offers no vertices —
    see the module docstring. ``None`` projected points are skipped.

    Returns ``(edge, vertex_index, point_3d, dist_px)`` or
    ``(None, None, None, inf)``. When several vertices are within
    tolerance, the CLOSEST TO THE CAMERA wins (smallest depth),
    ties broken by screen distance — the vertex the user sees.
    Two edges sharing a corner (e.g. a box corner) both offer that
    vertex; the front-most one wins, and the returned point is the
    same 3D corner either way.
    """
    best = None  # (depth, dist, edge, vertex_index, point_3d)
    for edge, points in edge_screens or []:
        if not points:
            continue
        edge_points = getattr(edge, "points", []) or []
        # Only a 1:1 projected list maps safely onto the 3D points.
        if len(points) != len(edge_points):
            continue
        for idx, projected in enumerate(points):
            if projected is None:
                continue
            sx, sy = projected[0], projected[1]
            depth = projected[2] if len(projected) > 2 else 0.0
            dist = math.hypot(float(x) - float(sx), float(y) - float(sy))
            if dist > tolerance_px:
                continue
            key = (float(depth), dist)
            if best is None or key < (best[0], best[1]):
                best = (float(depth), dist, edge, idx,
                        [float(v) for v in edge_points[idx]])
    if best is None:
        return None, None, None, float("inf")
    _depth, dist, edge, idx, point = best
    return edge, idx, point, dist


def pick_measure_target(edge_screens, x, y,
                        tolerance_px=VERTEX_TOLERANCE_PX):
    """What a Measure click at (x, y) hits: vertex or edge.

    Vertex first (within tolerance), else the edge under the cursor
    (``pick_edge_on_screen``, same tolerance). Returns
    ``("vertex", edge, vertex_index, point_3d)``,
    ``("edge", edge, None, None)`` or ``("none", None, None, None)``.
    A click mid-span — further than the tolerance from either end —
    returns the edge, never a vertex.
    """
    edge, idx, point, _dist = nearest_vertex_on_screen(
        edge_screens, x, y, tolerance_px=tolerance_px)
    if edge is not None:
        return "vertex", edge, idx, point
    edge, _dist, _pt = pick_edge_on_screen(
        edge_screens, x, y, tolerance_px=tolerance_px)
    if edge is not None:
        return "edge", edge, None, None
    return "none", None, None, None


# ----------------------------------------------------------------------
# Result dicts
# ----------------------------------------------------------------------
def _fmt_point(point) -> str:
    return f"({point[0]:.1f}, {point[1]:.1f}, {point[2]:.1f})"


def _vertex1_result(point, edge_id):
    return {
        "kind": "vertex1",
        "points_3d": [[float(v) for v in point]],
        "distance_mm": None,
        "edge_id": edge_id,
        "length_mm": None,
        "display": (f"Point 1 placed at {_fmt_point(point)}"
                    + (f" on {edge_id}" if edge_id else "")
                    + " — click a second vertex"),
    }


def _vertex2_result(point_a, point_b, distance):
    return {
        "kind": "vertex2",
        "points_3d": [[float(v) for v in point_a],
                      [float(v) for v in point_b]],
        "distance_mm": float(distance),
        "edge_id": None,
        "length_mm": None,
        "display": f"Distance: {distance:.1f} mm",
    }


def _edge_result(edge):
    length = edge_length(edge)
    points = getattr(edge, "points", []) or []
    start = [float(v) for v in points[0]] if points else []
    end = [float(v) for v in points[-1]] if points else []
    return {
        "kind": "edge",
        "points_3d": [start, end] if points else [],
        "distance_mm": None,
        "edge_id": getattr(edge, "id", None),
        "length_mm": float(length),
        "display": f"{getattr(edge, 'id', 'Edge')}: {length:.1f} mm",
    }


# ----------------------------------------------------------------------
# MeasureState — the click state machine
# ----------------------------------------------------------------------
class MeasureState:
    """State for one Measure-mode session.

    ``click()`` is the only entry point the viewport needs; ``esc()``
    clears everything; ``measure_edge()`` / ``measure_selected_edges()``
    cover the context-menu path for already-selected edges.
    """

    def __init__(self, tolerance_px=VERTEX_TOLERANCE_PX):
        self.tolerance_px = float(tolerance_px)
        self._point1 = None       # [x, y, z] of the first vertex, or None
        self._point1_edge_id = None
        self._point2 = None       # [x, y, z] of the second vertex, or None
        self.last_result = None   # last result dict, or None

    # -- state ---------------------------------------------------------
    @property
    def point1(self):
        return list(self._point1) if self._point1 is not None else None

    @property
    def point2(self):
        return list(self._point2) if self._point2 is not None else None

    @property
    def has_pending_point(self) -> bool:
        """A first vertex is placed and waiting for a second."""
        return self._point1 is not None and self._point2 is None

    @property
    def is_complete(self) -> bool:
        """A two-point measurement (or an edge length) is showing."""
        return self.last_result is not None and self.last_result["kind"] in (
            "vertex2", "edge", "edges")

    def esc(self):
        """Exit / clear: forget point 1, point 2 and the last result.

        Called on Esc, on toggling Measure off, on switching to Pick
        Edge / Pick Face, and on model load/clear. Returns None.
        """
        self._point1 = None
        self._point1_edge_id = None
        self._point2 = None
        self.last_result = None

    # -- viewport clicks ------------------------------------------------
    def click(self, screen_x, screen_y, projected_edges):
        """A viewport click in Measure mode.

        ``screen_x`` / ``screen_y`` are display pixels (Qt coords,
        origin top-left, y down — the UI's ``_qt_to_display()``
        output); ``projected_edges`` is ``_project_edges()`` output.
        Returns ``(kind, result_dict)`` with kind one of
        "vertex1" | "vertex2" | "edge" | "none".

        A missed click ("none") never clears a pending point 1.
        Clicking a third vertex (after a completed two-point
        measurement) starts a new measurement with that vertex as
        point 1. Clicking an edge clears any pending point 1 — the
        edge measurement replaces it.
        """
        if not projected_edges:
            result = {
                "kind": "none",
                "points_3d": [],
                "distance_mm": None,
                "edge_id": None,
                "length_mm": None,
                "display": "No model loaded — import a CAD model first.",
            }
            self.last_result = result
            return "none", result

        target, edge, _idx, point = pick_measure_target(
            projected_edges, screen_x, screen_y,
            tolerance_px=self.tolerance_px)

        if target == "vertex":
            # A completed two-point measurement is showing: this
            # click starts a fresh one.
            if self._point1 is not None and self._point2 is not None:
                self._point1 = None
                self._point2 = None
            if self._point1 is None:
                self._point1 = [float(v) for v in point]
                self._point1_edge_id = getattr(edge, "id", None)
                result = _vertex1_result(point, self._point1_edge_id)
                self.last_result = result
                return "vertex1", result
            # Second vertex. Clicking the same vertex again is not a
            # measurement — keep point 1 and say so.
            if point == self._point1:
                result = {
                    "kind": "vertex1",
                    "points_3d": [[float(v) for v in self._point1]],
                    "distance_mm": None,
                    "edge_id": self._point1_edge_id,
                    "length_mm": None,
                    "display": ("Same vertex — click a different "
                                "vertex for point 2"),
                }
                self.last_result = result
                return "vertex1", result
            self._point2 = [float(v) for v in point]
            distance = distance_between(self._point1, self._point2)
            result = _vertex2_result(self._point1, self._point2, distance)
            self.last_result = result
            return "vertex2", result

        if target == "edge":
            # An edge measurement replaces any pending point 1.
            self._point1 = None
            self._point1_edge_id = None
            self._point2 = None
            result = _edge_result(edge)
            self.last_result = result
            return "edge", result

        result = {
            "kind": "none",
            "points_3d": [],
            "distance_mm": None,
            "edge_id": None,
            "length_mm": None,
            "display": ("No vertex or edge near that click — move closer "
                        "to a corner or a blue edge line."),
        }
        self.last_result = result
        return "none", result

    # -- already-selected edges (context menu) ---------------------------
    def measure_edge(self, edge):
        """Measure one already-selected edge (context menu).

        Does not enter Measure mode and does not need a click: the
        coordinator calls this from "Measure Selected Edge" with the
        selected edge, draws the result with
        ``draw_measure_result(plotter, result)`` and shows
        ``result["display"]``. Clears any pending vertex measurement
        so the next viewport click starts fresh.
        """
        if edge is None:
            result = {
                "kind": "none",
                "points_3d": [],
                "distance_mm": None,
                "edge_id": None,
                "length_mm": None,
                "display": "No edge selected.",
            }
            self.last_result = result
            return result
        self._point1 = None
        self._point1_edge_id = None
        self._point2 = None
        result = _edge_result(edge)
        self.last_result = result
        return result

    def measure_selected_edges(self, edges):
        """Measure several already-selected edges at once.

        Returns ``{"kind": "edges", "lengths": [...], "length_mm":
        total, "display": multi-line text}`` — the old dialog's
        content, for a context-menu / dialog that lists each edge
        and the total. Empty input gives kind "none".
        """
        edges = list(edges or [])
        if not edges:
            result = {
                "kind": "none",
                "points_3d": [],
                "distance_mm": None,
                "edge_id": None,
                "length_mm": None,
                "lengths": [],
                "display": "No edge selected.",
            }
            self.last_result = result
            return result
        self._point1 = None
        self._point1_edge_id = None
        self._point2 = None
        lengths = [{"edge_id": getattr(e, "id", None),
                    "length_mm": edge_length(e)} for e in edges]
        total = sum(item["length_mm"] for item in lengths)
        lines = [f"{item['edge_id']}: {item['length_mm']:.1f} mm"
                 for item in lengths]
        result = {
            "kind": "edges",
            "points_3d": [],
            "distance_mm": None,
            "edge_id": None,
            "length_mm": float(total),
            "lengths": lengths,
            "display": ("\n".join(lines)
                        + f"\n\nTotal: {total:.1f} mm "
                          f"on {len(edges)} edge(s)."),
        }
        self.last_result = result
        return result
