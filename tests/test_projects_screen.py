"""Tests for the Projects screen widget (ui/projects_screen.py).

Run:  QT_QPA_PLATFORM=offscreen python -m pytest tests/test_projects_screen.py -q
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
from PySide6.QtWidgets import QApplication, QPushButton

from ui.projects_screen import ProjectsScreen


def _callbacks(calls):
    return {
        "new_project": lambda: calls.append("new_project"),
        "open_recent": lambda path: calls.append(("open_recent", path)),
        "nav": lambda section: calls.append(("nav", section)),
    }


@pytest.fixture
def screen():
    app = QApplication.instance() or QApplication([])
    calls = []
    win = ProjectsScreen(_callbacks(calls))
    win.show()
    app.processEvents()
    yield win, calls
    win.close()


def _project_items():
    return [
        {"path": "/tmp/bracket.step", "name": "T-Joint Bracket",
         "format": "STEP", "size_mb": 4.2, "edges": 6, "robot": "UR12e",
         "state": "SIMULATED", "badge": "blue", "modified_label": "12 min ago"},
        {"path": "/tmp/flange.stl", "name": "Exhaust Flange",
         "format": "STL", "size_mb": 2.6, "edges": 2, "robot": "UR12e",
         "state": "DRAFT", "badge": "grey", "modified_label": "3 days ago"},
    ]


def test_construction_and_empty_state(screen):
    win, _calls = screen
    assert win.empty_label.isVisible()
    assert "No projects yet" in win.empty_label.text()
    assert win._grid_widget.isVisible()
    assert not win._table.isVisible()
    assert win.grid_btn.isChecked()
    assert win._nav_buttons["Projects"].isChecked()


def test_set_projects_shows_cards_and_table_rows(screen):
    win, _calls = screen
    app = QApplication.instance()
    win.set_projects(_project_items())
    app.processEvents()
    assert not win.empty_label.isVisible()
    assert len(win._project_cards) == 2
    assert win._table.rowCount() == 2
    assert win._table.item(1, 0).text() == "Exhaust Flange"


def test_click_project_card_opens_recent(screen):
    win, calls = screen
    app = QApplication.instance()
    win.set_projects(_project_items())
    app.processEvents()
    card, _item = win._project_cards[0]
    QTest.mouseClick(card, Qt.LeftButton)
    app.processEvents()
    assert ("open_recent", "/tmp/bracket.step") in calls


def test_list_view_row_click_opens_recent(screen):
    win, calls = screen
    app = QApplication.instance()
    win.set_projects(_project_items())
    app.processEvents()
    win.list_btn.click()
    app.processEvents()
    assert win._table.isVisible()
    assert not win._grid_widget.isVisible()
    pos = win._table.visualRect(win._table.model().index(1, 0)).center()
    QTest.mouseClick(win._table.viewport(), Qt.LeftButton, pos=pos)
    app.processEvents()
    assert ("open_recent", "/tmp/flange.stl") in calls


def test_search_filter_narrows_cards(screen):
    win, _calls = screen
    app = QApplication.instance()
    win.set_projects(_project_items())
    app.processEvents()
    win.search_box.setText("flange")
    app.processEvents()
    visible = [c for c, _i in win._project_cards if c.isVisible()]
    assert len(visible) == 1
    assert win._table.isRowHidden(0)
    assert not win._table.isRowHidden(1)


def test_new_project_and_nav_callbacks(screen):
    win, calls = screen
    app = QApplication.instance()
    new_btn = next(b for b in win.findChildren(QPushButton)
                   if b.text() == "New project")
    new_btn.click()
    app.processEvents()
    assert "new_project" in calls
    win._nav_buttons["Home"].click()
    app.processEvents()
    assert ("nav", "Home") in calls
