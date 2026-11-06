"""Screen-space edge picking for the WeldOS viewport.

Why this module exists — bug found 2026-11-06:
  The old UI used ``plotter.enable_point_picking(callback,
  left_clicking=True, use_picker=True)``. With ``use_picker=True``
  PyVista calls the callback as ``callback(point, picker)`` — TWO
  arguments — but our callback took one (``point``). Every click
  raised ``TypeError`` inside PyVista's ``try_callback`` wrapper,
  which swallows exceptions, so clicks silently did nothing: no
  edge could ever be selected. Calling ``enable_point_picking``
  a second time also raised ``PyVistaPickingError`` ("Picking is
  already enabled"), so toggling Select mode or re-loading a file
  broke picking as well.

  The new picking does not use PyVista's picking at all:
  * The UI projects each edge's 3D points to screen (display)
    pixels with the VTK renderer, then finds the nearest edge
    segment in screen space. Tolerance is in pixels — what the
    user actually sees — not in mm, which changes with zoom.
  * Hover and click use the same function, so the edge you see
    highlighted is exactly the edge a click selects.
  * Ctrl+drag orbit/pan and click-select are decided by the
    ``ViewportInteraction`` state machine below. It is pure
    logic (no Qt, no VTK), so it is unit-tested directly.

Interaction contract (what the user asked for, 2026-11-06):
  * Move the mouse (no buttons): the edge under the cursor is
    highlighted; moving away clears the highlight.
  * Click an edge: it toggles selected. Clicking more edges
    adds them — multi-select. Clicking empty space changes
    nothing (Clear exists for deselecting).
  * Ctrl + left-drag: orbit (rotate) the view — handled by
    VTK's trackball camera, the UI lets the event through.
  * Ctrl + right-drag: pan (move) the model — handled by the
    UI with :func:`pan_shift`, grab-style (the model follows
    the cursor).
  * Scroll: zoom (VTK). Right-click (no drag): context menu.
  * Plain left-drag (no Ctrl): does nothing — it must NOT
    orbit, or a click that moves a pixel would spin the model
    instead of selecting.
"""
import math

# Click vs drag: if the mouse moved further than this (pixels)
# between press and release, it was a drag, not a click.
CLICK_MAX_MOVE_PX = 6
# How close the cursor must be to an edge line on screen (pixels)
# for hover / click to count as "on" that edge.
HOVER_TOLERANCE_PX = 12.0


# ----------------------------------------------------------------------
# 2D geometry (screen space)
# ----------------------------------------------------------------------
def dist_point_to_segment_2d(px, py, ax, ay, bx, by):
    """Distance (px) from point P to segment AB, plus closest point.

    Returns (distance, closest_x, closest_y, t) with t in [0, 1]
    along AB.
    """
    vx, vy = bx - ax, by - ay
    wx, wy = px - ax, py - ay
    seg_len2 = vx * vx + vy * vy
    if seg_len2 == 0:
        return math.hypot(px - ax, py - ay), ax, ay, 0.0
    t = max(0.0, min(1.0, (wx * vx + wy * vy) / seg_len2))
    cx, cy = ax + vx * t, ay + vy * t
    return math.hypot(px - cx, py - cy), cx, cy, t


def pick_edge_on_screen(edge_screens, x, y, tolerance_px=HOVER_TOLERANCE_PX):
    """Pick the edge under screen point (x, y).

    ``edge_screens`` is a list of ``(edge, [(sx, sy, depth), ...])``
    with the edge's points already projected to screen pixels, in
    the same coordinate system as (x, y) (origin top-left, y down).
    ``depth`` is the VTK display depth (0 = nearest the camera,
    1 = farthest); points given as 2-tuples are treated as depth 0.

    Returns ``(edge, dist_px, (sx, sy))`` or ``(None, inf, None)``.
    Edges with fewer than 2 projected points are skipped.

    When several edges are within tolerance, the one CLOSEST TO
    THE CAMERA wins — that is the edge the user actually sees.
    A back edge hidden behind the model must not steal a click
    from the front edge drawn over it. Ties in depth are broken
    by screen distance.
    """
    best = None  # (depth, dist, edge, point)
    for edge, points in edge_screens:
        if not points or len(points) < 2:
            continue
        for a, b in zip(points, points[1:]):
            ax, ay, az = a[0], a[1], (a[2] if len(a) > 2 else 0.0)
            bx, by, bz = b[0], b[1], (b[2] if len(b) > 2 else 0.0)
            dist, cx, cy, t = dist_point_to_segment_2d(x, y, ax, ay, bx, by)
            if dist > tolerance_px:
                continue
            depth = az + (bz - az) * t
            key = (depth, dist)
            if best is None or key < (best[0], best[1]):
                best = (depth, dist, edge, (cx, cy))
    if best is None:
        return None, float("inf"), None
    _depth, dist, edge, point = best
    return edge, dist, point


def nearest_edge_to_point_3d(point, edges, max_dist_mm=25.0):
    """Nearest edge to a 3D point (mm), as (edge, distance).

    Kept as a fallback / for tests. The viewport uses screen
    picking (above) instead — a 3D tolerance in mm changes with
    zoom, a pixel tolerance does not.
    """
    best, best_dist = None, max_dist_mm
    for edge in edges:
        for a, b in zip(edge.points, edge.points[1:]):
            dist = _point_to_segment_dist_3d(point, a, b)
            if dist < best_dist:
                best, best_dist = edge, dist
    return best, best_dist


def _point_to_segment_dist_3d(point, a, b) -> float:
    ax, ay, az = a
    bx, by, bz = b
    px, py, pz = point
    vx, vy, vz = bx - ax, by - ay, bz - az
    wx, wy, wz = px - ax, py - ay, pz - az
    seg_len2 = vx * vx + vy * vy + vz * vz
    t = 0.0 if seg_len2 == 0 else max(0.0, min(1.0, (wx * vx + wy * vy + wz * vz) / seg_len2))
    cx, cy, cz = ax + vx * t, ay + vy * t, az + vz * t
    return math.sqrt((px - cx) ** 2 + (py - cy) ** 2 + (pz - cz) ** 2)


# ----------------------------------------------------------------------
# 3D -> screen projection (VTK renderer, duck-typed for tests)
# ----------------------------------------------------------------------
def project_point_to_screen(renderer, x, y, z, display_height_px):
    """Project a world point to Qt screen pixels.

    ``renderer`` is a vtkRenderer (``plotter.renderer``).
    Returns ``(sx, sy, depth)`` in Qt coordinates (origin
    top-left, y down), with ``depth`` the VTK display depth
    (0 = nearest the camera, 1 = farthest), or ``None`` if the
    point is behind the camera.

    VTK display coordinates have their origin at the bottom-left,
    so the y axis is flipped here.
    """
    camera = renderer.GetActiveCamera()
    cam_pos = camera.GetPosition()
    focal = camera.GetFocalPoint()
    view_dir = [f - p for f, p in zip(focal, cam_pos)]
    rel = [x - cam_pos[0], y - cam_pos[1], z - cam_pos[2]]
    if sum(r * d for r, d in zip(rel, view_dir)) <= 0:
        return None  # behind the camera — projection is meaningless
    renderer.SetWorldPoint(x, y, z, 1.0)
    renderer.WorldToDisplay()
    dx, dy, dz = renderer.GetDisplayPoint()
    return (float(dx), float(display_height_px - dy), float(dz))


def project_edges_to_screen(renderer, edges, display_height_px):
    """Project every edge to screen pixels.

    Returns a list of ``(edge, [(sx, sy, depth), ...])``. An edge
    whose points are all behind the camera gets an empty point
    list and is skipped by :func:`pick_edge_on_screen`.
    """
    out = []
    for edge in edges:
        pts = []
        for p in edge.points:
            projected = project_point_to_screen(
                renderer, float(p[0]), float(p[1]), float(p[2]),
                display_height_px)
            if projected is not None:
                pts.append(projected)
        out.append((edge, pts))
    return out


# ----------------------------------------------------------------------
# Ctrl + right-drag pan (grab-style: the model follows the cursor)
# ----------------------------------------------------------------------
def pan_shift(position, focal_point, view_up, dx_px, dy_px,
              distance, factor=0.002):
    """Camera shift for a pan of (dx_px, dy_px) Qt pixels.

    ``dx_px`` > 0 means the mouse moved right, ``dy_px`` > 0
    means it moved down (Qt coordinates, y down). The camera —
    both its position and its focal point — moves so the model
    appears to follow the cursor: right-drag moves the model
    right, down-drag moves it down.

    Returns ``(new_position, new_focal_point)`` as lists.
    ``distance`` is the camera-to-focal-point distance in mm;
    the shift scales with it so panning feels the same at any
    zoom level.
    """
    pos = [float(v) for v in position]
    foc = [float(v) for v in focal_point]
    up = [float(v) for v in view_up]
    view_dir = [f - p for f, p in zip(foc, pos)]
    view_len = math.sqrt(sum(v * v for v in view_dir)) or 1.0
    view_dir = [v / view_len for v in view_dir]
    # Screen-right = view direction x world-up.
    right = _cross(view_dir, up)
    right_len = math.sqrt(sum(v * v for v in right)) or 1.0
    right = [v / right_len for v in right]
    # True screen-up, orthonormal to view direction and right.
    up_true = _cross(right, view_dir)
    scale = float(distance) * factor
    shift = [(-dx_px * scale) * r + (dy_px * scale) * u
             for r, u in zip(right, up_true)]
    return ([p + s for p, s in zip(pos, shift)],
            [f + s for f, s in zip(foc, shift)])


def _cross(a, b):
    return [a[1] * b[2] - a[2] * b[1],
            a[2] * b[0] - a[0] * b[2],
            a[0] * b[1] - a[1] * b[0]]


# ----------------------------------------------------------------------
# Viewport interaction state machine (pure logic, no Qt / VTK)
# ----------------------------------------------------------------------
class ViewportInteraction:
    """Decides what a mouse event means in the viewport.

    The UI feeds it Qt mouse events (press / move / release with
    the Ctrl state and which buttons are held) and it returns a
    plain action string. The UI then either handles the action
    itself or lets the event through to VTK.

    Actions:
      * ``"orbit"``       — Ctrl + left-drag: let VTK orbit.
      * ``"pan"``         — Ctrl + right-drag: UI pans (dx, dy).
      * ``"hover"``       — no buttons: UI runs screen picking.
      * ``"click-select"``— plain left click: UI picks + toggles.
      * ``"context-menu"``— plain right click: UI shows the menu.
      * ``"swallow"``     — plain left-drag: eat the event so the
                            model does not orbit while selecting.
      * ``"none"``        — nothing to do.
    ``move()`` / ``release()`` return ``(action, data)`` where
    data is ``(x, y)`` for hover/click-select/context-menu,
    ``(dx, dy)`` for pan, and ``None`` otherwise.
    """

    def __init__(self):
        self._press_pos = None       # (x, y) of the press
        self._press_button = None    # "left" | "right" | "middle"
        self._press_ctrl = False
        self._last_pos = None        # (x, y) of the last move
        self._moved_far = False      # moved past CLICK_MAX_MOVE_PX

    # -- events ------------------------------------------------------
    def press(self, x, y, ctrl, button):
        """A mouse button went down. Returns an action string."""
        self._press_pos = (float(x), float(y))
        self._last_pos = (float(x), float(y))
        self._press_button = button
        self._press_ctrl = bool(ctrl)
        self._moved_far = False
        if button == "left" and ctrl:
            return "orbit"
        if button == "right" and ctrl:
            return "pan"
        if button == "left":
            return "swallow"
        if button == "right":
            return "swallow"
        return "none"  # middle button: let VTK handle it

    def move(self, x, y, ctrl, buttons):
        """Mouse moved. ``buttons`` is a set like {"left"}.

        Returns (action, data).
        """
        x, y = float(x), float(y)
        if self._press_pos is not None:
            dx = x - self._press_pos[0]
            dy = y - self._press_pos[1]
            if math.hypot(dx, dy) > CLICK_MAX_MOVE_PX:
                self._moved_far = True
        if self._press_button == "left" and self._press_ctrl:
            self._last_pos = (x, y)
            return ("orbit", None)
        if self._press_button == "right" and self._press_ctrl:
            last = self._last_pos or (x, y)
            delta = (x - last[0], y - last[1])
            self._last_pos = (x, y)
            return ("pan", delta)
        if self._press_button in ("left", "right") and not self._press_ctrl:
            self._last_pos = (x, y)
            return ("swallow", None)
        if not buttons:
            self._last_pos = (x, y)
            return ("hover", (x, y))
        self._last_pos = (x, y)
        return ("none", None)

    def release(self, x, y, ctrl, button):
        """A mouse button went up. Returns (action, data)."""
        x, y = float(x), float(y)
        was_press_button = self._press_button
        was_press_ctrl = self._press_ctrl
        moved_far = self._moved_far
        if self._press_pos is not None:
            if math.hypot(x - self._press_pos[0],
                          y - self._press_pos[1]) > CLICK_MAX_MOVE_PX:
                moved_far = True
        self._press_pos = None
        self._press_button = None
        self._press_ctrl = False
        self._last_pos = (x, y)
        if button == "left" and was_press_button == "left":
            if was_press_ctrl:
                return ("none", None)
            if not moved_far:
                return ("click-select", (x, y))
            return ("none", None)
        if button == "right" and was_press_button == "right":
            if was_press_ctrl:
                return ("none", None)
            if not moved_far:
                return ("context-menu", (x, y))
            return ("none", None)
        return ("none", None)

    def cancel(self):
        """Mouse left the viewport: forget any press in progress."""
        self._press_pos = None
        self._press_button = None
        self._press_ctrl = False
        self._last_pos = None
        self._moved_far = False
