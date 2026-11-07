"""Timeline tracks widget — the bottom panel of the WeldOS Workspace.

Draws the design's timeline: a time ruler, one row per track
(Robot motion, Weld seam, Arc on / gas, Collision check,
Reach / singularity), coloured segments per move, and an orange
playhead at the current time. Clicking a track seeks (the parent
connects ``seek_requested``).

Unlike the design's prototype, the time display rolls over
properly: 60.0 s shows as 01:00.0, never 00:60.0.
"""
from PySide6.QtCore import QPointF, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QWidget

KIND_COLORS = {
    "weld": "#0B6FD6",
    "approach": "#93C5FD",
    "travel": "#9CA3AF",
    "retract": "#D1D5DB",
    "arc": "#0B6FD6",
    "reach": "#F59E0B",
    "collision_pass": "#16A34A",
    "collision_warn": "#F59E0B",
    "collision_fail": "#DC2626",
}

LABEL_WIDTH = 120
RULER_HEIGHT = 22
ROW_HEIGHT = 20


def format_time(seconds: float) -> str:
    """Seconds -> "MM:SS.t" (rolls over at 60, unlike the prototype)."""
    seconds = max(0.0, float(seconds))
    minutes = int(seconds // 60)
    secs = seconds - minutes * 60
    return f"{minutes:02d}:{secs:04.1f}"


class TimelineWidget(QWidget):
    """Painted timeline tracks + playhead. Click to seek."""

    seek_requested = Signal(float)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._tracks: list = []  # [(label, [segment, ...]), ...]
        self._total_s = 0.0
        self._time_s = 0.0
        self.setMinimumHeight(RULER_HEIGHT + ROW_HEIGHT)

    # -- data -----------------------------------------------------------
    def set_tracks(self, tracks, total_s: float):
        """tracks: [(label, segments)], segment = {start_s, end_s,
        kind, label (optional)}."""
        self._tracks = list(tracks)
        self._total_s = max(0.0, float(total_s))
        self.setMinimumHeight(RULER_HEIGHT + ROW_HEIGHT * max(1, len(tracks)))
        self.update()

    def set_time(self, seconds: float):
        self._time_s = max(0.0, min(float(seconds), self._total_s))
        self.update()

    def time_s(self) -> float:
        return self._time_s

    def total_s(self) -> float:
        return self._total_s

    # -- geometry -------------------------------------------------------
    def _x_for_time(self, t: float) -> float:
        width = max(1, self.width() - LABEL_WIDTH - 8)
        if self._total_s <= 0:
            return LABEL_WIDTH
        return LABEL_WIDTH + (t / self._total_s) * width

    def _time_for_x(self, x: float) -> float:
        width = max(1, self.width() - LABEL_WIDTH - 8)
        if self._total_s <= 0:
            return 0.0
        return max(0.0, min(self._total_s, (x - LABEL_WIDTH) / width * self._total_s))

    # -- interaction ----------------------------------------------------
    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton and event.position().x() >= LABEL_WIDTH:
            self.seek_requested.emit(self._time_for_x(event.position().x()))

    # -- painting -------------------------------------------------------
    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.fillRect(self.rect(), QColor("#F4F5F7"))
        if not self._tracks:
            painter.setPen(QColor("#6B7280"))
            painter.drawText(LABEL_WIDTH, RULER_HEIGHT + ROW_HEIGHT - 6,
                             "No path yet — select edges and Generate Path.")
            return
        # Ruler.
        painter.setPen(QColor("#9CA3AF"))
        step = 30.0 if self._total_s > 120 else 10.0
        t = 0.0
        while t <= self._total_s + 1e-9:
            x = self._x_for_time(t)
            painter.drawLine(int(x), 4, int(x), RULER_HEIGHT - 4)
            painter.setPen(QColor("#6B7280"))
            painter.drawText(int(x) + 2, 12, format_time(t)[:-2])
            painter.setPen(QColor("#9CA3AF"))
            t += step
        # Tracks.
        for row, (label, segments) in enumerate(self._tracks):
            y = RULER_HEIGHT + row * ROW_HEIGHT
            painter.setPen(QColor("#4B5563"))
            painter.drawText(6, y + ROW_HEIGHT - 6, label)
            for seg in segments:
                x0 = self._x_for_time(seg["start_s"])
                x1 = self._x_for_time(seg["end_s"])
                kind = seg.get("kind", "travel")
                color = QColor(KIND_COLORS.get(kind, "#9CA3AF"))
                if kind.startswith("collision"):
                    # Diamond marker at the segment midpoint.
                    cx = (x0 + x1) / 2
                    cy = y + ROW_HEIGHT / 2
                    r = 5
                    painter.setBrush(color)
                    painter.setPen(Qt.NoPen)
                    painter.drawPolygon([
                        QPointF(cx, cy - r), QPointF(cx + r, cy),
                        QPointF(cx, cy + r), QPointF(cx - r, cy),
                    ])
                    continue
                painter.setBrush(color)
                painter.setPen(Qt.NoPen)
                painter.drawRoundedRect(int(x0), int(y + 4), max(2, int(x1 - x0)),
                                        ROW_HEIGHT - 8, 2, 2)
                if seg.get("label") and x1 - x0 > 28:
                    painter.setPen(QColor("#FFFFFF"))
                    painter.drawText(int(x0) + 4, int(y + ROW_HEIGHT - 6),
                                     str(seg["label"]))
        # Playhead.
        px = self._x_for_time(self._time_s)
        painter.setPen(QPen(QColor("#F97316"), 2))
        painter.drawLine(int(px), 0, int(px), self.height())
        painter.setBrush(QColor("#F97316"))
        painter.setPen(Qt.NoPen)
        painter.drawRect(int(px) - 4, 0, 8, 6)
