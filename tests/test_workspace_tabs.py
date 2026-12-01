"""GUI tests for feedback fixes items 2 and 3 (2026-11-10):

  * Item 2 — CAD ribbon: Labels / Align / Section buttons removed;
    Pick Face mode next to Pick Edge, mutually exclusive, clicking
    a face adds all its surrounding edges to the selection.
  * Item 3 — Geometry and Optimization tabs removed; ribbon page
    count and _show_workspace_tab index mapping updated; the
    Select-off snap-back bug is fixed (Pick Edge can be toggled
    off now that the Geometry-tab Edge button is gone).
  * The side bug from item 1: _set_select_mode(False) used to snap
    back to True because the Geometry-tab Edge button's toggled
    lambda always called _set_select_mode(True).

Round-2 ribbon cleanup (2026-11-11, items 1 and 3) is covered
at the bottom of this file: CAD "Load Sample" / Classify group
gone, Simulation Verify + Analyse groups gone.

Offscreen, importorskip pattern like tests/test_gui_smoke.py.
"""
import os
import sys
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

pytest.importorskip("PySide6.QtGui", reason="QtGui not importable (no libEGL?)")
pytest.importorskip("pyvistaqt", reason="pyvistaqt not installed")

from PySide6.QtCore import QPointF, Qt
from PySide6.QtWidgets import QApplication, QPushButton

from ui.main_window import WORKSPACE_TABS, MainWindow


@pytest.fixture(scope="module")
def window():
    app = QApplication.instance() or QApplication([])
    win = MainWindow()
    win.show()
    app.processEvents()
    assert win.load_sample_model() is True
    app.processEvents()
    assert len(win.all_edges) == 16
    assert win._face_set is not None
    # Offscreen Qt has no GL context, so real projection collapses.
    # Stub both projections with controlled layouts (same pattern as
    # tests/test_gui_smoke.py): edge 1 along y=50, edge 2 along
    # y=150; the first face as a triangle covering (110, 80).
    def _fake_edge_screens():
        e1, e2 = win.all_edges[0], win.all_edges[1]
        screens = [
            (e1, [(10.0, 50.0, 0.5), (210.0, 50.0, 0.5)]),
            (e2, [(10.0, 150.0, 0.5), (210.0, 150.0, 0.5)]),
        ]
        screens += [(e, []) for e in win.all_edges[2:]]
        return screens

    def _fake_face_screens():
        face = win._face_set.faces[0]
        return [(face, [((10.0, 50.0, 0.5), (210.0, 50.0, 0.5),
                         (110.0, 150.0, 0.5))])]

    win._project_edges = _fake_edge_screens
    win._project_faces = _fake_face_screens
    yield win
    win.close()


def _qt_pos(display_x, display_y, win):
    """Display px (Qt-style, origin top-left) -> Qt logical coords."""
    sx, sy, _rh = win._display_scale()
    h = max(win.plotter.height(), 1)
    return (display_x / sx, h - display_y / sy)


def _ribbon_buttons(win, page_index):
    return win.ribbon_stack.widget(page_index).findChildren(QPushButton)


def _button_texts(win, page_index):
    return [b.text().replace("\n", " ") for b in _ribbon_buttons(win, page_index)]


# ----------------------------------------------------------------------
# Item 3 — tabs removed
# ----------------------------------------------------------------------
def test_workspace_tabs_are_home_cad_pathgen_simulation_robot(window):
    assert WORKSPACE_TABS == ("Home", "CAD", "Path Generation",
                              "Simulation", "Robot")
    assert "Geometry" not in WORKSPACE_TABS
    assert "Optimization" not in WORKSPACE_TABS
    assert set(window._workspace_tab_buttons) == set(WORKSPACE_TABS)


def test_ribbon_has_four_pages(window):
    assert window.ribbon_stack.count() == 4


def test_workspace_tab_page_mapping(window):
    window._show_workspace_tab("CAD")
    assert window.ribbon_stack.currentIndex() == 0
    window._show_workspace_tab("Path Generation")
    assert window.ribbon_stack.currentIndex() == 1
    window._show_workspace_tab("Simulation")
    assert window.ribbon_stack.currentIndex() == 2
    window._show_workspace_tab("Robot")
    assert window.ribbon_stack.currentIndex() == 3
    assert window.right_tabs.currentIndex() == 2  # Robot panel
    window._show_workspace_tab("CAD")
    assert window.ribbon_stack.currentIndex() == 0
    assert window.right_tabs.currentIndex() == 0  # Properties panel


def test_reposition_base_reachable_from_robot_tab(window):
    assert any("Reposition Base" in t for t in _button_texts(window, 3))


def test_flow_step_names_unchanged(window):
    # The Flow wizard is separate from the tab bar — its step names
    # stay as they are even though the tabs changed.
    from ui.main_window import FLOW_STEPS

    assert FLOW_STEPS[0] == "CAD Import"
    assert FLOW_STEPS[6] == "Collision Detection"
    assert len(FLOW_STEPS) == 8


# ----------------------------------------------------------------------
# Item 2 — CAD ribbon buttons removed, Pick Face added
# ----------------------------------------------------------------------
def test_cad_ribbon_has_no_labels_align_section(window):
    texts = " | ".join(_button_texts(window, 0))
    assert "Labels" not in texts
    assert "Align" not in texts
    assert "Section" not in texts
    # The group titles stay.
    assert "Pick Face" in texts
    assert "Pick Edge" in texts
    assert "Auto Detect" in texts
    assert "Move Model" in texts


def test_cad_ribbon_group_titles_kept(window):
    from PySide6.QtWidgets import QLabel

    titles = [lbl.text() for lbl in
              window.ribbon_stack.widget(0).findChildren(QLabel)]
    for group in ("Import", "Detect", "Modify", "Inspect"):
        assert group in titles
    # Classify group removed 2026-11-11 (round-2 item 1).
    assert "Classify" not in titles


# ----------------------------------------------------------------------
# Round 2 (2026-11-11) — ribbon cleanup, items 1 and 3
# ----------------------------------------------------------------------
def test_cad_ribbon_round2_removals(window):
    """Item 1: "Load Sample" gone from Import; "Seam Type" and
    "Verify" gone with the whole Classify group. The rest of the
    CAD ribbon stays."""
    texts = _button_texts(window, 0)
    joined = " | ".join(texts)
    assert "Load Sample" not in joined
    assert "Seam Type" not in joined
    assert "Verify" not in joined
    assert "Material" not in texts
    for kept in ("Import CAD", "Auto Detect", "Pick Edge", "Pick Face",
                 "Select All", "Clear", "Move Model", "Measure"):
        assert kept in texts


def test_simulation_ribbon_round2_removals(window):
    """Item 3: "Full Simulation" (Analyse group) and "Reach Map" /
    "Collision Check" (Verify group) gone with both groups. The
    Run group (Simulate, Reset, Record) stays."""
    texts = _button_texts(window, 2)
    joined = " | ".join(texts)
    assert "Full Simulation" not in joined
    assert "Reach Map" not in joined
    assert "Collision Check" not in joined
    for kept in ("Simulate", "Reset", "Record"):
        assert kept in texts


def test_simulation_ribbon_group_titles_round2(window):
    from PySide6.QtWidgets import QLabel

    titles = [lbl.text() for lbl in
              window.ribbon_stack.widget(2).findChildren(QLabel)]
    assert "Run" in titles
    assert "Verify" not in titles
    assert "Analyse" not in titles


def test_check_reach_still_reachable_without_ribbon(window, monkeypatch):
    """_check_reach lost both ribbon buttons but is still called
    from the viewport context menu and the Design Shortcuts popup,
    so the method must still exist and run (dialog stubbed out —
    QMessageBox.information is modal and would hang offscreen)."""
    import ui.main_window as mw

    shown = []
    monkeypatch.setattr(
        mw.QMessageBox, "information",
        lambda *args, **kwargs: shown.append(args[1]))
    assert callable(window._check_reach)
    window._check_reach()  # no edges selected -> "Nothing selected"
    assert shown == ["Nothing selected"]
    window._select_all_edges()
    window._check_reach()  # reachability report for the selection
    assert shown[-1] == "Check Reach — UR12e (1300 mm)"
    window._clear_selection()


def test_load_sample_still_reachable_without_ribbon(window):
    """load_sample_model lost its ribbon button but is still called
    from the Home screen and the Design Shortcuts popup, so the
    method must still exist and load the sample."""
    assert callable(window.load_sample_model)
    assert window.load_sample_model() is True


def test_pick_face_mutually_exclusive_with_pick_edge(window):
    assert window._pick_mode == "edge"
    assert window.select_button.isChecked()
    assert not window.face_button.isChecked()
    window.face_button.click()
    assert window._pick_mode == "face"
    assert window.face_button.isChecked()
    assert window._select_mode is True  # face mode needs Select on
    window.face_button.click()
    assert window._pick_mode == "edge"
    assert not window.face_button.isChecked()
    assert window._select_mode is True


def test_pick_face_selects_all_surrounding_edges(window):
    window._clear_selection()
    # One edge already selected by hand — face click must ADD to it.
    first = window.all_edges[1]
    window._toggle_edge(first)
    assert window.selected_edges == [first]
    window.face_button.click()
    assert window._pick_mode == "face"
    try:
        face = window._face_set.faces[0]
        expected_ids = window._face_set.edges_for_face(face.id)
        assert expected_ids, "stubbed face must surround some edges"
        x, y = _qt_pos(110.0, 80.0, window)  # inside the stub triangle
        window._pick_face_at(x, y)
        by_id = {e.id: e for e in window.all_edges}
        for edge_id in expected_ids:
            assert by_id[edge_id] in window.selected_edges
        assert first in window.selected_edges  # multi-select kept it
    finally:
        window.face_button.click()
        window._clear_selection()


def test_pick_face_miss_selects_nothing(window):
    window._clear_selection()
    window.face_button.click()
    assert window._pick_mode == "face"
    try:
        x, y = _qt_pos(400.0, 400.0, window)  # outside the stub triangle
        window._pick_face_at(x, y)
        assert window.selected_edges == []
    finally:
        window.face_button.click()
        window._clear_selection()


def test_hover_face_in_face_mode(window):
    window.face_button.click()
    assert window._pick_mode == "face"
    try:
        x, y = _qt_pos(110.0, 80.0, window)
        window._hover_face_at(x, y)
        assert window._hover_face is window._face_set.faces[0]
        assert window._hover_face_edge_ids != []
        x, y = _qt_pos(400.0, 400.0, window)
        window._hover_face_at(x, y)
        assert window._hover_face is None
    finally:
        window.face_button.click()


def test_face_set_built_on_sample_load(window):
    # The sample (two plates) groups into logical faces, each with
    # surrounding edges that match Edge ids in the Edges list.
    assert len(window._face_set.faces) > 0
    all_ids = {e.id for e in window.all_edges}
    for face in window._face_set.faces:
        for edge_id in face.boundary_edge_ids:
            assert edge_id in all_ids


def test_select_mode_can_be_toggled_off_now(window):
    """Regression for the item-1 side bug: _set_select_mode(False)
    snapped back to True because the Geometry-tab Edge button's
    toggled lambda always called _set_select_mode(True). That
    button is gone with the Geometry tab, so Pick Edge can now
    actually be toggled off."""
    assert window._select_mode is True
    window.select_button.click()  # toggles Pick Edge off
    assert window._select_mode is False
    assert not window.select_button.isChecked()
    assert window._pick_mode == "edge"
    window.select_button.click()  # back on
    assert window._select_mode is True
    assert window.select_button.isChecked()
