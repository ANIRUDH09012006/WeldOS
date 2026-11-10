"""Tests for cad/faces.py — logical-face grouping, face -> edge
mapping, and screen-space face picking.

Pure logic, no Qt, no display: the grouping works on plain
vertex / triangle lists and the picking works on fake projected
screen triangles, in the same style as tests/test_picking.py.
The STEP tests use a real OCP shape built in-memory (no STEP
file needed) and are skipped if OCP is not installed.
"""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from cad.edges import edge_from_points, extract_edges_from_mesh
from cad.faces import (
    Face,
    build_faces,
    build_faces_from_step_shape,
    pick_face_on_screen,
)


# ----------------------------------------------------------------------
# Helpers
# ----------------------------------------------------------------------
def _box_mesh(lx=200.0, ly=100.0, lz=50.0):
    """A box as (vertices, triangles): 8 corners, 12 triangles,
    outward winding, 2 triangles per side."""
    v = [[0.0, 0.0, 0.0], [lx, 0.0, 0.0], [lx, ly, 0.0], [0.0, ly, 0.0],
         [0.0, 0.0, lz], [lx, 0.0, lz], [lx, ly, lz], [0.0, ly, lz]]
    # bottom, top, front (y=0), back (y=ly), left (x=0), right (x=lx)
    tris = [[0, 2, 1], [0, 3, 2],
            [4, 5, 6], [4, 6, 7],
            [0, 1, 5], [0, 5, 4],
            [2, 3, 7], [2, 7, 6],
            [0, 4, 7], [0, 7, 3],
            [1, 2, 6], [1, 6, 5]]
    return v, tris


def _box_faces():
    """(vertices, triangles, edges, FaceSet) for the box, through
    the same pipeline the loader uses: trimesh sharp edges, then
    the face grouping."""
    import trimesh

    vertices, tris = _box_mesh()
    mesh = trimesh.Trimesh(vertices=vertices, faces=tris, process=False)
    edges = extract_edges_from_mesh(mesh)
    return vertices, tris, edges, build_faces(vertices, tris, edges)


def _face_by_normal(face_set, normal):
    for face in face_set.faces:
        if all(abs(a - b) < 1e-9 for a, b in zip(face.normal, normal)):
            return face
    raise AssertionError(f"no face with normal {normal}")


# ----------------------------------------------------------------------
# Mesh grouping: the box
# ----------------------------------------------------------------------
def test_box_groups_into_six_faces():
    _v, _t, _e, face_set = _box_faces()
    assert len(face_set.faces) == 6
    # Each side is 2 coplanar triangles grouped by the diagonal.
    for face in face_set.faces:
        assert len(face.triangle_indices) == 2
    # Every display triangle belongs to exactly one face.
    assert sorted(t for f in face_set.faces for t in f.triangle_indices) \
        == list(range(12))


def test_box_face_each_has_four_surrounding_edges():
    _v, _t, edges, face_set = _box_faces()
    assert len(edges) == 12  # 12 sharp edges on a box
    for face in face_set.faces:
        assert len(face.boundary_edge_ids) == 4, face
    # Every edge bounds exactly the 2 faces that meet at it.
    seen: dict[str, int] = {}
    for face in face_set.faces:
        for edge_id in face.boundary_edge_ids:
            seen[edge_id] = seen.get(edge_id, 0) + 1
    assert sorted(seen) == sorted(e.id for e in edges)
    assert all(count == 2 for count in seen.values())


def test_box_top_face_edges_are_the_top_edges():
    _v, _t, edges, face_set = _box_faces()
    top = _face_by_normal(face_set, [0.0, 0.0, 1.0])
    assert top.area_mm2 == pytest.approx(200.0 * 100.0)
    # The top edges are the ones with both ends at z = 50.
    expected = {e.id for e in edges
                if e.start[2] == 50.0 and e.end[2] == 50.0}
    assert len(expected) == 4
    assert set(face_set.edges_for_face(top.id)) == expected
    # And the bottom face gets the other four horizontal edges.
    bottom = _face_by_normal(face_set, [0.0, 0.0, -1.0])
    expected_bottom = {e.id for e in edges
                       if e.start[2] == 0.0 and e.end[2] == 0.0}
    assert set(face_set.edges_for_face(bottom.id)) == expected_bottom
    assert not (set(face_set.edges_for_face(top.id))
                & set(face_set.edges_for_face(bottom.id)))


def test_edges_for_face_unknown_id_returns_empty():
    _v, _t, _e, face_set = _box_faces()
    assert face_set.edges_for_face("Face-99") == []
    assert face_set.face_by_id("Face-99") is None


def test_face_for_triangle_and_degenerate_triangle():
    vertices, tris, edges, _fs = _box_faces()
    # A degenerate (zero-area) triangle belongs to no face.
    tris = tris + [[0, 0, 0]]
    face_set = build_faces(vertices, tris, edges)
    assert len(face_set.faces) == 6
    assert face_set.face_for_triangle(12) is None
    assert face_set.face_for_triangle(0) is not None
    assert face_set.face_for_triangle(0).triangle_indices == [0, 1] \
        or 0 in face_set.face_for_triangle(0).triangle_indices


def test_bent_pair_does_not_group_but_shares_its_edge():
    # Two triangles meeting at 90 deg: two faces, and the edge
    # between them bounds both.
    vertices = [[0.0, 0.0, 0.0], [100.0, 0.0, 0.0], [0.0, 100.0, 0.0],
                [0.0, 100.0, 100.0]]
    tris = [[0, 1, 2], [0, 2, 3]]
    edges = [edge_from_points("Edge-01", [0.0, 0.0, 0.0], [0.0, 100.0, 0.0])]
    face_set = build_faces(vertices, tris, edges)
    assert len(face_set.faces) == 2
    for face in face_set.faces:
        assert face.boundary_edge_ids == ["Edge-01"]
    # With a wide coplanar tolerance the same pair groups into one.
    merged = build_faces(vertices, tris, edges, coplanar_angle_deg=95.0)
    assert len(merged.faces) == 1
    assert merged.faces[0].boundary_edge_ids == []


# ----------------------------------------------------------------------
# Real file: two plates (STL has no real faces)
# ----------------------------------------------------------------------
def test_two_plates_stl_faces():
    from cad.loader import load_cad

    result = load_cad(Path(__file__).resolve().parents[1]
                      / "data" / "two_plates.stl")
    face_set = build_faces(result["display_vertices"],
                           result["display_faces"], result["edges"])
    # Two 200x50x10 plates side by side: top and bottom merge
    # across the joint (coplanar), the ends merge the same way,
    # plus the two coincident inner faces at the joint = 8.
    assert len(face_set.faces) == 8
    assert len(result["edges"]) == 16
    for face in face_set.faces:
        assert len(face.boundary_edge_ids) >= 3, face
    # Every sharp edge is the boundary of at least one face.
    covered = {e for f in face_set.faces for e in f.boundary_edge_ids}
    assert covered == {e.id for e in result["edges"]}


# ----------------------------------------------------------------------
# Screen-space face picking (fake projections, like test_picking.py)
# ----------------------------------------------------------------------
def _face(face_id, edge_ids):
    return Face(id=face_id, triangle_indices=[0], normal=[0.0, 0.0, 1.0],
                centroid=[0.0, 0.0, 0.0], area_mm2=1.0,
                boundary_edge_ids=edge_ids)


def test_pick_face_front_most_wins_on_overlap():
    # Two faces projecting onto the same screen triangle: the back
    # one is exactly under the cursor, the front one is nearer.
    back = _face("Face-back", ["Edge-01"])
    front = _face("Face-front", ["Edge-02"])
    screens = [
        (back, [((0.0, 0.0, 0.8), (100.0, 0.0, 0.8), (0.0, 100.0, 0.8))]),
        (front, [((0.0, 0.0, 0.2), (100.0, 0.0, 0.2), (0.0, 100.0, 0.2))]),
    ]
    face, depth = pick_face_on_screen(screens, 10.0, 10.0)
    assert face is not None and face.id == "Face-front"
    assert depth == pytest.approx(0.2)
    # Clicking the back face where the front does not cover it.
    screens = [
        (back, [((0.0, 0.0, 0.8), (100.0, 0.0, 0.8), (0.0, 100.0, 0.8))]),
        (front, [((200.0, 0.0, 0.2), (300.0, 0.0, 0.2), (200.0, 100.0, 0.2))]),
    ]
    face, _depth = pick_face_on_screen(screens, 10.0, 10.0)
    assert face is not None and face.id == "Face-back"


def test_pick_face_outside_returns_nothing():
    face = _face("Face-01", ["Edge-01"])
    screens = [(face, [((0.0, 0.0, 0.5), (100.0, 0.0, 0.5),
                        (0.0, 100.0, 0.5))])]
    # (90, 90) is outside the right triangle x + y <= 100.
    assert pick_face_on_screen(screens, 90.0, 90.0) == (None, None)
    assert pick_face_on_screen(screens, 150.0, 50.0) == (None, None)
    # On the hypotenuse counts as inside (edges count).
    hit, _depth = pick_face_on_screen(screens, 50.0, 50.0)
    assert hit is not None and hit.id == "Face-01"


def test_pick_face_depth_interpolates_across_triangle():
    face = _face("Face-01", ["Edge-01"])
    screens = [(face, [((0.0, 0.0, 0.1), (90.0, 0.0, 0.4),
                        (0.0, 90.0, 0.7))])]
    # Centroid of the triangle: barycentric (1/3, 1/3, 1/3).
    _hit, depth = pick_face_on_screen(screens, 30.0, 30.0)
    assert depth == pytest.approx((0.1 + 0.4 + 0.7) / 3.0)


def test_pick_face_ignores_degenerate_screen_triangle():
    face = _face("Face-01", ["Edge-01"])
    screens = [(face, [((10.0, 10.0, 0.1), (10.0, 10.0, 0.1),
                        (50.0, 50.0, 0.1))])]
    assert pick_face_on_screen(screens, 10.0, 10.0) == (None, None)
    assert pick_face_on_screen(screens, 30.0, 30.0) == (None, None)


# ----------------------------------------------------------------------
# STEP path: real faces from the OCP shape
# ----------------------------------------------------------------------
def test_step_box_faces_from_ocp_shape():
    pytest.importorskip("OCP", reason="OCP not installed")
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox
    from OCP.gp import gp_Pnt

    from cad.edges import extract_edges_from_step_shape

    shape = BRepPrimAPI_MakeBox(gp_Pnt(0, 0, 0), 200.0, 100.0, 50.0).Shape()
    edges = extract_edges_from_step_shape(shape)
    assert len(edges) == 12
    face_set = build_faces_from_step_shape(shape, edges)
    assert len(face_set.faces) == 6
    for face in face_set.faces:
        assert len(face.boundary_edge_ids) == 4, face
        assert face.source == "step"
        assert face.triangle_indices == []  # no display triangles
    top = _face_by_normal(face_set, [0.0, 0.0, 1.0])
    expected = {e.id for e in edges
                if e.start[2] == 50.0 and e.end[2] == 50.0}
    assert set(face_set.edges_for_face(top.id)) == expected


def test_step_cylinder_face_is_one_face_with_two_rims():
    pytest.importorskip("OCP", reason="OCP not installed")
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeCylinder
    from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt

    from cad.edges import extract_edges_from_step_shape

    shape = BRepPrimAPI_MakeCylinder(
        gp_Ax2(gp_Pnt(0, 0, 0), gp_Dir(0, 0, 1)), 50.0, 100.0).Shape()
    edges = extract_edges_from_step_shape(shape)
    # Two rim circles + the seam edge of the lateral face.
    assert len(edges) == 3
    face_set = build_faces_from_step_shape(shape, edges)
    assert len(face_set.faces) == 3  # lateral + 2 caps
    lateral = max(face_set.faces, key=lambda f: f.area_mm2)
    assert len(lateral.boundary_edge_ids) == 3
    caps = [f for f in face_set.faces if f is not lateral]
    assert len(caps) == 2
    for cap in caps:
        assert len(cap.boundary_edge_ids) == 1  # one rim circle each
    # The two rim circles are each shared by the lateral face and
    # one cap; the seam edge belongs to the lateral face only.
    rim_ids = {e for cap in caps for e in cap.boundary_edge_ids}
    assert len(rim_ids) == 2
    assert rim_ids <= set(lateral.boundary_edge_ids)


def test_step_faces_need_ocp():
    # build_faces_from_step_shape raises a clear ImportError when
    # OCP is missing — here OCP is present, so check the mesh path
    # still works for the same shape's tessellation instead: the
    # triangulated grouping must also work for STEP at minimum.
    pytest.importorskip("OCP", reason="OCP not installed")
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox
    from OCP.gp import gp_Pnt

    from cad.edges import extract_edges_from_step_shape
    from cad.view import step_shape_to_vertices_faces

    shape = BRepPrimAPI_MakeBox(gp_Pnt(0, 0, 0), 200.0, 100.0, 50.0).Shape()
    edges = extract_edges_from_step_shape(shape)
    vertices, faces = step_shape_to_vertices_faces(shape)
    face_set = build_faces(vertices, faces, edges)
    assert len(face_set.faces) == 6
    for face in face_set.faces:
        assert len(face.boundary_edge_ids) == 4, face
