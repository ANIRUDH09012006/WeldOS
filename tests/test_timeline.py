"""Tests for the timeline tracks widget (ui/timeline.py).

Run: QT_QPA_PLATFORM=offscreen python -m pytest tests/test_timeline.py -q
"""
import os
import sys
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

pytest.importorskip("PySide6.QtGui", reason="QtGui not importable (no libEGL?)")

from PySide6.QtWidgets import QApplication

from ui.timeline import TimelineWidget, format_time


def test_format_time_rolls_over():
    # The design prototype showed "00:60.0" — ours must not.
    assert format_time(0) == "00:00.0"
    assert format_time(5.3) == "00:05.3"
    assert format_time(60.0) == "01:00.0"
    assert format_time(169.8) == "02:49.8"
    assert format_time(-3) == "00:00.0"


def test_set_tracks_and_time():
    app = QApplication.instance() or QApplication([])
    widget = TimelineWidget()
    widget.resize(600, 120)
    widget.show()
    app.processEvents()
    tracks = [
        ("Robot motion", [
            {"start_s": 0.0, "end_s": 5.0, "kind": "travel"},
            {"start_s": 5.0, "end_s": 40.0, "kind": "weld", "label": "W-01"},
        ]),
        ("Arc on / gas", [
            {"start_s": 5.0, "end_s": 40.0, "kind": "arc"},
        ]),
    ]
    widget.set_tracks(tracks, 40.0)
    assert widget.total_s() == 40.0
    widget.set_time(12.5)
    assert widget.time_s() == 12.5
    # Clamped to the total.
    widget.set_time(999.0)
    assert widget.time_s() == 40.0
    # Repaints without crashing (offscreen).
    widget.repaint()
    app.processEvents()


def test_click_seeks():
    app = QApplication.instance() or QApplication([])
    widget = TimelineWidget()
    widget.resize(600, 120)
    widget.show()
    app.processEvents()
    widget.set_tracks([("Robot motion", [
        {"start_s": 0.0, "end_s": 40.0, "kind": "weld"},
    ])], 40.0)
    got = []
    widget.seek_requested.connect(got.append)
    from PySide6.QtCore import QPoint, Qt
    from PySide6.QtTest import QTest

    # Click halfway across the track area -> ~20 s.
    x = 120 + (600 - 120 - 8) / 2
    QTest.mouseClick(widget, Qt.LeftButton, pos=QPoint(int(x), 40))
    assert got and 15.0 < got[0] < 25.0
