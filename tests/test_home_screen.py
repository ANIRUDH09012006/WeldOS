"""Tests for the Home screen widget (ui/home_screen.py) — dark Project Hub.

Run:  QT_QPA_PLATFORM=offscreen python -m pytest tests/test_home_screen.py -q
"""
import os
import sys
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

pytest.importorskip("PySide6.QtGui", reason="QtGui not importable (no libEGL?)")

from PySide6.QtCore import QDate, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLabel

from ui.home_screen import LEARN_TOPICS, HomeScreen


def _callbacks(calls):
    return {
        "new_project": lambda: calls.append("new_project"),
        "import_cad": lambda: calls.append("import_cad"),
        "open_project": lambda: calls.append("open_project"),
        "open_recent": lambda path: calls.append(("open_recent", path)),
        "load_sample": lambda: calls.append("load_sample"),
        "learn": lambda topic: calls.append(("learn", topic)),
        "nav": lambda section: calls.append(("nav", section)),
    }


@pytest.fixture
def screen():
    app = QApplication.instance() or QApplication([])
    calls = []
    win = HomeScreen(_callbacks(calls), user_name="Anirudh")
    win.show()
    app.processEvents()
    yield win, calls
    win.close()


def _recent_items():
    return [
        {"path": "/tmp/bracket.step", "name": "T-Joint Bracket",
         "format": "STEP", "size_mb": 4.2, "edges": 6, "robot": "UR12e",
         "state": "SIMULATED", "badge": "blue", "modified_label": "12 min ago"},
        {"path": "/tmp/flange.stl", "name": "Exhaust Flange",
         "format": "STL", "size_mb": 2.6, "edges": 2, "robot": "UR12e",
         "state": "DRAFT", "badge": "grey", "modified_label": "3 days ago"},
    ]


def test_construction_and_greeting(screen):
    win, _calls = screen
    assert "Anirudh" in win.greeting_label.text()
    assert win.greeting_label.text().startswith(
        ("Good morning", "Good afternoon", "Good evening"))
    assert win.search_box.placeholderText() == "Search projects"
    # Date line is the real current date, in small caps.
    assert win.date_label.text() == QDate.currentDate().toString(
        "dddd, d MMMM").upper()
    # No data yet: honest empty state, no invented projects.
    assert win.empty_label.isVisible()
    assert "No recent projects yet" in win.empty_label.text()
    # Default cell status never claims a real controller is connected.
    first_card = win._cell_layout.itemAt(0).widget()
    labels = [label.text() for label in first_card.findChildren(QLabel)]
    assert "SIMULATED" in labels
    assert "UR12e, Cell 02" in labels
    second_card = win._cell_layout.itemAt(1).widget()
    labels2 = [label.text() for label in second_card.findChildren(QLabel)]
    assert "OFFLINE" in labels2
    assert "No controller connected" in " ".join(labels2)
    # Icon rail: the four sections, Home active, no CAD Library.
    assert set(win._nav_buttons) == {"Home", "Projects", "Robot Library",
                                     "Settings"}
    assert win._nav_buttons["Home"].isChecked()


def test_set_recent_and_search_filter(screen):
    win, _calls = screen
    app = QApplication.instance()
    win.set_recent(_recent_items())
    app.processEvents()
    assert win._table.rowCount() == 2
    assert win.recent_heading.text() == "Recent projects — 2 projects"
    assert not win.empty_label.isVisible()
    assert not hasattr(win, "load_sample_card")
    # Table contents: name / robot / welds / modified / status dot+text.
    assert win._table.item(0, 0).text() == "T-Joint Bracket"
    assert win._table.item(0, 1).text() == "UR12e"
    assert win._table.item(0, 2).text() == "6"
    assert win._table.item(0, 3).text() == "12 min ago"
    status_texts = [label.text() for label in
                    win._table.cellWidget(0, 4).findChildren(QLabel)]
    assert "SIMULATED" in status_texts
    status_texts2 = [label.text() for label in
                     win._table.cellWidget(1, 4).findChildren(QLabel)]
    assert "DRAFT" in status_texts2

    win.search_box.setText("flange")
    app.processEvents()
    assert win.recent_heading.text() == "Recent projects — 1 project"
    assert win._table.isRowHidden(0)
    assert not win._table.isRowHidden(1)

    win.search_box.setText("")
    app.processEvents()
    assert win.recent_heading.text() == "Recent projects — 2 projects"
    assert not win._table.isRowHidden(0)


def test_click_recent_row_opens_recent(screen):
    win, calls = screen
    app = QApplication.instance()
    win.set_recent(_recent_items())
    app.processEvents()
    pos = win._table.visualRect(win._table.model().index(0, 0)).center()
    QTest.mouseClick(win._table.viewport(), Qt.LeftButton, pos=pos)
    app.processEvents()
    assert ("open_recent", "/tmp/bracket.step") in calls


def test_click_new_project_card(screen):
    win, calls = screen
    app = QApplication.instance()
    card = win._action_cards["new_project"]
    QTest.mouseClick(card, Qt.LeftButton)
    app.processEvents()
    assert "new_project" in calls


def test_click_import_cad_card(screen):
    win, calls = screen
    app = QApplication.instance()
    card = win._action_cards["import_cad"]
    QTest.mouseClick(card, Qt.LeftButton)
    app.processEvents()
    assert "import_cad" in calls


def test_empty_recent_shows_empty_state_and_sample(screen):
    win, calls = screen
    app = QApplication.instance()
    win.set_recent([])
    app.processEvents()
    assert win.empty_label.isVisible()
    assert win.recent_heading.text() == "Recent projects — 0 projects"
    assert win._table.rowCount() == 0
    assert hasattr(win, "load_sample_card")
    QTest.mouseClick(win.load_sample_card, Qt.LeftButton)
    app.processEvents()
    assert "load_sample" in calls


def test_nav_and_learn_callbacks(screen):
    win, calls = screen
    app = QApplication.instance()
    win._nav_buttons["Robot Library"].click()
    app.processEvents()
    assert ("nav", "Robot Library") in calls
    # LEARN links: the first one is the 6-minute weld-path guide.
    # The button shows the topic on two lines (" — " -> newline) so
    # it fits the sidebar; the callback still gets the full topic.
    assert LEARN_TOPICS[0].endswith("6 min guide")
    shown = LEARN_TOPICS[0].replace(" — ", "\n")
    links = [b for b in win.findChildren(object)
             if hasattr(b, "text") and b.text() == shown]
    assert links
    links[0].click()
    app.processEvents()
    assert ("learn", LEARN_TOPICS[0]) in calls
