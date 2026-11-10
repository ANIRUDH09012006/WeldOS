"""GUI tests for feedback fix item 4 (2026-11-10):

  * Right Properties / Welding / Robot panel tabs scroll vertically
    (the user said "left side bar" but means this right panel —
    the Browser is on the left).
  * The bottom timeline panel is bounded so expanding it cannot
    squeeze the workspace splitter.
  * Save / Edit lock: fields locked by default, Edit unlocks,
    Save persists via the existing save handlers and re-locks;
    the lock persists across tab switches; action buttons
    (Generate Path / Export / Deploy) stay usable while locked.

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

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QApplication, QPushButton, QScrollArea,
)

from ui.main_window import MainWindow


@pytest.fixture(scope="module")
def window():
    app = QApplication.instance() or QApplication([])
    win = MainWindow()
    win.show()
    app.processEvents()
    assert win.load_sample_model() is True
    app.processEvents()
    yield win
    win.close()


def _find_button(win, text):
    for btn in win.findChildren(QPushButton):
        if btn.text() == text:
            return btn
    raise AssertionError(f"no button {text!r}")


def _fields_enabled(win, index):
    return [w.isEnabled() for w in win._panel_editables[index]]


# ----------------------------------------------------------------------
# Scroll
# ----------------------------------------------------------------------
def test_right_panel_tabs_are_scroll_areas(window):
    assert window.right_tabs.count() == 3
    for index in range(3):
        area = window.right_tabs.widget(index)
        assert isinstance(area, QScrollArea)
        assert area.widgetResizable() is True
        assert area.horizontalScrollBarPolicy() == Qt.ScrollBarAlwaysOff
        assert area.verticalScrollBarPolicy() == Qt.ScrollBarAsNeeded


def test_timeline_panel_is_bounded(window):
    assert window._timeline_panel.maximumHeight() == 210
    assert window.timeline_widget.maximumHeight() == 160
    assert window._workspace_splitter.minimumHeight() >= 240


def test_timeline_collapse_still_works(window):
    window.show_workspace("CAD")
    QApplication.instance().processEvents()
    assert window.timeline_widget.isVisible()
    window.collapse_button.click()
    assert not window.timeline_widget.isVisible()
    assert window.collapse_button.text() == "Expand"
    window.collapse_button.click()
    assert window.timeline_widget.isVisible()
    assert window.collapse_button.text() == "Collapse"


# ----------------------------------------------------------------------
# Save / Edit lock — state machine
# ----------------------------------------------------------------------
def test_locked_by_default_on_all_tabs(window):
    assert window._panel_locked is True
    assert window.edit_button.text() == "Edit"
    assert not window.save_button.isEnabled()
    for index in range(3):
        window.right_tabs.setCurrentIndex(index)
        assert window._panel_locked is True
        assert _fields_enabled(window, index) == [False] * len(
            window._panel_editables[index])
        assert len(window._panel_editables[index]) > 0
    window.right_tabs.setCurrentIndex(0)


def test_action_buttons_stay_usable_while_locked(window):
    window.right_tabs.setCurrentIndex(0)
    assert window._panel_locked is True
    assert _find_button(window, "Generate Path").isEnabled()
    assert _find_button(window, "Deploy").isEnabled()
    assert _find_button(window, "Export edge points CSV…").isEnabled()


def test_edit_unlocks_and_save_relocks_properties(window):
    window.right_tabs.setCurrentIndex(0)
    window._select_all_edges()
    assert window._panel_locked is True
    assert not window.seam_name_edit.isEnabled()
    window.edit_button.click()
    assert window._panel_locked is False
    assert window.seam_name_edit.isEnabled()
    assert window.seam_type_box.isEnabled()
    assert window.leg_spin.isEnabled()
    assert window.save_button.isEnabled()
    assert window.edit_button.text() == "Editing…"
    # Change values, then Save persists them via the existing
    # handlers and locks again.
    window.seam_name_edit.setText("W-99_TestName")
    window.leg_spin.setValue(6.0)
    window.save_button.click()
    assert window._panel_locked is True
    assert not window.seam_name_edit.isEnabled()
    assert not window.seam_type_box.isEnabled()
    assert not window.leg_spin.isEnabled()
    assert not window.save_button.isEnabled()
    last_edge = window.selected_edges[-1]
    assert window._seam_names.get(last_edge.id) == "W-99_TestName"
    assert window._leg_sizes.get(last_edge.id) == 6.0
    window._clear_selection()


def test_edit_unlocks_and_save_relocks_welding(window):
    window.right_tabs.setCurrentIndex(1)
    assert not window.current_spin.isEnabled()
    window.edit_button.click()
    assert window.current_spin.isEnabled()
    assert window.weave_check.isEnabled()
    window.current_spin.setValue(200.0)
    window.save_button.click()
    assert window._panel_locked is True
    assert not window.current_spin.isEnabled()
    assert window._weld_params().current_a == 200.0
    window.right_tabs.setCurrentIndex(0)


def test_edit_unlocks_and_save_relocks_robot(window):
    window.right_tabs.setCurrentIndex(2)
    assert not window.base_x_spin.isEnabled()
    # Joint sliders are Part 2 telemetry, not editable fields:
    # Edit must never enable them.
    assert all(not s.isEnabled() for s in window.joint_sliders)
    window.edit_button.click()
    assert window.base_x_spin.isEnabled()
    assert all(not s.isEnabled() for s in window.joint_sliders)
    window.base_x_spin.setValue(123.0)
    window.save_button.click()
    assert window._panel_locked is True
    assert not window.base_x_spin.isEnabled()
    assert window._base[0] == 123.0
    window.right_tabs.setCurrentIndex(0)


def test_lock_persists_across_tab_switches(window):
    window.right_tabs.setCurrentIndex(0)
    assert window._panel_locked is True
    window.edit_button.click()
    assert window._panel_locked is False
    window.right_tabs.setCurrentIndex(1)
    assert window._panel_locked is False
    assert all(_fields_enabled(window, 1))
    window.right_tabs.setCurrentIndex(2)
    assert window._panel_locked is False
    assert all(_fields_enabled(window, 2))
    window.right_tabs.setCurrentIndex(0)
    assert window._panel_locked is False
    assert all(_fields_enabled(window, 0))
    window.save_button.click()
    assert window._panel_locked is True
    window.right_tabs.setCurrentIndex(1)
    assert window._panel_locked is True
    assert not any(_fields_enabled(window, 1))
    window.right_tabs.setCurrentIndex(0)
