"""Tests for the Flow screen (ui/flow_screen.py) and its controller
interface on MainWindow.

Run: QT_QPA_PLATFORM=offscreen python -m pytest tests/test_flow_screen.py -q
"""
import os
import sys
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

pytest.importorskip("PySide6.QtGui", reason="QtGui not importable (no libEGL?)")
pytest.importorskip("pyvistaqt", reason="pyvistaqt not installed")

from PySide6.QtWidgets import QApplication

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


def test_flow_screen_has_eight_steps(window):
    flow = window.flow_screen
    assert flow.stack.count() == 8
    assert len(flow._step_buttons) == 8
    window.show_flow(0)
    assert flow.stack.currentIndex() == 0
    assert flow.step_label.text() == "Step 1 of 8"
    window.show_flow(4)
    assert flow.stack.currentIndex() == 4
    assert flow.step_label.text() == "Step 5 of 8"
    assert flow.next_button.text() == "Next: Simulation"
    window.show_flow(7)
    assert flow.next_button.text() == "Finish"


def test_flow_seams_and_detection(window):
    window._select_all_edges()
    seams = window.flow_seams()
    assert len(seams) == 16
    assert all(s["confidence"] is not None for s in seams)
    assert sum(s["length_mm"] for s in seams) == pytest.approx(1660.0, abs=1.0)
    # Detection with a higher min length drops the 10 mm edges.
    window.flow_set_detection_params({"min_length": 50.0})
    window.flow_run_detection()
    assert len(window.all_edges) == 10  # 6x200 + 4x100
    # Min length 20 still drops the 10 mm edges (they are below 20).
    window.flow_set_detection_params({"min_length": 20.0})
    window.flow_run_detection()
    assert len(window.all_edges) == 10
    # Reload the sample to restore the full 16-edge model.
    assert window.load_sample_model() is True
    assert len(window.all_edges) == 16
    window._clear_selection()


def test_flow_path_moves_and_totals(window):
    window.load_sample_model()
    window._select_all_edges()
    moves = window.generate_path(silent=True)
    assert moves is not None
    assert len(moves) == 16 * 4  # travel/approach/weld/retract per seam
    totals = window.flow_totals()
    assert totals["waypoints"] > 0
    assert totals["cycle_time_s"] > 0
    assert 0 < totals["arc_on_pct"] < 100
    # Sequence reorder moves a weld up.
    first = window.flow_sequence()[0]
    window.flow_move_sequence(first, 1)
    assert window.flow_sequence()[1] == first
    window._clear_selection()


def test_flow_reach_and_deployment(window):
    window.load_sample_model()
    window._select_all_edges()
    results = window.flow_reach_results()
    assert len(results) == 16
    assert all(r["state"] == "PASS" for r in results)
    state = window.flow_deployment_state()
    assert state["params_ok"] is True
    assert state["collision_open"] == 0
    assert state["sim_done"] is False
    assert state["operator_certified"] is False
    window.flow_set_operator_certified(True)
    assert window.flow_deployment_state()["operator_certified"] is True
    window.flow_set_operator_certified(False)
    window._clear_selection()


def test_flow_urscript_is_marked_preview(window):
    window.load_sample_model()
    window._select_all_edges()
    window.generate_path(silent=True)
    text = window.flow_urscript()
    assert "NOT validated for execution" in text
    assert "def WELDOS_WELD():" in text
    assert "movel(" in text
    window._clear_selection()


def test_flow_model_stats(window):
    window.load_sample_model()
    stats = window.flow_model_stats()
    assert stats is not None
    assert stats["edges"] == 16
    assert stats["bodies"] == 1
    assert stats["faces"] > 0
    assert stats["bbox"][0] == pytest.approx(200.0, abs=1.0)
