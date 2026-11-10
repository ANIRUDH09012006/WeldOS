"""Tests for the Robot Library screen widget (ui/robot_library_screen.py).

Run:  QT_QPA_PLATFORM=offscreen python -m pytest tests/test_robot_library_screen.py -q
"""
import os
import sys
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

pytest.importorskip("PySide6.QtGui", reason="QtGui not importable (no libEGL?)")

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from ui.robot_library_screen import ROBOT_MODELS, RobotLibraryScreen


def _callbacks(calls):
    return {
        "select_robot": lambda model: calls.append(("select_robot", model)),
        "nav": lambda section: calls.append(("nav", section)),
    }


@pytest.fixture
def screen():
    app = QApplication.instance() or QApplication([])
    calls = []
    win = RobotLibraryScreen(_callbacks(calls))
    win.show()
    app.processEvents()
    yield win, calls
    win.close()


def test_seven_models_ur12e_first_and_preselected(screen):
    win, _calls = screen
    assert len(ROBOT_MODELS) == 7
    assert ROBOT_MODELS[0]["name"] == "UR12e"
    assert ROBOT_MODELS[0]["reach_mm"] == 1300
    assert ROBOT_MODELS[0]["payload_kg"] == 12
    assert ROBOT_MODELS[0]["repeatability_mm"] == 0.05
    assert ROBOT_MODELS[0].get("configured") is True
    assert len(win._cards) == 7
    # UR12e is pre-selected; the other six are library entries only.
    assert win.selected_model()["name"] == "UR12e"
    ur12e_card, _model, selected_label = win._cards[0]
    assert selected_label.isVisible()
    assert selected_label.text() == "Selected"  # Lucide check icon sits beside it
    # The design's six models are all present with their specs.
    names = [m["name"] for _c, m, _l in win._cards]
    assert names[1:] == ["UR10e", "KUKA KR 10 R1100", "ABB GoFa CRB 15000",
                         "FANUC CRX-10iA", "UR20", "KUKA LBR iisy 11"]
    assert win._nav_buttons["Robot Library"].isChecked()


def test_filter_buttons_narrow_the_list(screen):
    win, _calls = screen
    app = QApplication.instance()
    win._filter_buttons["Cobots"].click()
    app.processEvents()
    assert len(win.visible_models()) == 6
    assert all(m["type"] == "Cobot" for m in win.visible_models())
    win._filter_buttons["Industrial"].click()
    app.processEvents()
    assert [m["name"] for m in win.visible_models()] == ["KUKA KR 10 R1100"]
    win._filter_buttons["All"].click()
    app.processEvents()
    assert len(win.visible_models()) == 7


def test_click_card_selects_it(screen):
    win, _calls = screen
    app = QApplication.instance()
    ur20_card, _model, selected_label = win._cards[5]
    assert win._cards[5][1]["name"] == "UR20"
    QTest.mouseClick(ur20_card, Qt.LeftButton)
    app.processEvents()
    assert win.selected_model()["name"] == "UR20"
    assert selected_label.isVisible()
    assert not win._cards[0][2].isVisible()


def test_use_selected_calls_select_robot_with_ur12e_by_default(screen):
    win, calls = screen
    app = QApplication.instance()
    win.use_button.click()
    app.processEvents()
    assert len(calls) == 1
    kind, model = calls[0]
    assert kind == "select_robot"
    assert model["name"] == "UR12e"
    assert model["reach_mm"] == 1300
    assert model["payload_kg"] == 12
    assert model["repeatability_mm"] == 0.05


def test_use_selected_after_picking_another_robot(screen):
    win, calls = screen
    app = QApplication.instance()
    QTest.mouseClick(win._cards[1][0], Qt.LeftButton)
    app.processEvents()
    win.use_button.click()
    app.processEvents()
    assert calls == [("select_robot", dict(ROBOT_MODELS[1]))]


def test_nav_callback(screen):
    win, calls = screen
    app = QApplication.instance()
    win._nav_buttons["Settings"].click()
    app.processEvents()
    assert ("nav", "Settings") in calls
