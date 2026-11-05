"""Fusion 360-style theme for WeldOS.

Fusion 360's look, in Qt terms:
  * Dark charcoal top toolbar / application bar
  * Light-grey Browser (left) and Properties (right) panels
  * Light-grey 3D canvas with a blue selection colour
  * A bottom Timeline strip showing the workflow steps
  * Autodesk blue accent (#0696d7), selection blue (#0078d4)

This is only styling — no logic lives here.
"""

FUSION_BLUE = "#0696d7"
SELECTION_BLUE = "#0078d4"
TOP_BAR_BG = "#2b2b2b"
PANEL_BG = "#f2f2f2"
TIMELINE_BG = "#e6e6e6"

FUSION_QSS = """
QMainWindow { background: #f2f2f2; }
QToolBar {
    background: #2b2b2b;
    color: #ffffff;
    border: none;
    spacing: 4px;
    padding: 4px;
}
QToolBar QToolButton {
    background: transparent;
    color: #ffffff;
    border: 1px solid transparent;
    border-radius: 4px;
    padding: 6px 10px;
    font-size: 12px;
}
QToolBar QToolButton:hover { background: #3d3d3d; }
QToolBar QToolButton:checked { background: #0696d7; }
QToolBar QLabel { color: #bbbbbb; font-size: 11px; }
QTreeWidget, QListWidget {
    background: #ffffff;
    border: 1px solid #d0d0d0;
    font-size: 12px;
}
QTreeWidget::item:selected, QListWidget::item:selected {
    background: #0078d4;
    color: #ffffff;
}
QPushButton {
    background: #ffffff;
    border: 1px solid #c0c0c0;
    border-radius: 4px;
    padding: 6px 10px;
    font-size: 12px;
}
QPushButton:hover { border-color: #0696d7; }
QPushButton:default, QPushButton[primary="true"] {
    background: #0696d7;
    color: #ffffff;
    border-color: #0696d7;
}
QTabWidget::pane { border: 1px solid #d0d0d0; background: #ffffff; }
QTabBar::tab { padding: 6px 10px; background: #e6e6e6; border: 1px solid #d0d0d0; }
QTabBar::tab:selected { background: #ffffff; border-bottom-color: #ffffff; }
QLabel { font-size: 12px; }
QLabel[heading="true"] { font-weight: bold; font-size: 12px; color: #333333; }
QStatusBar { background: #e6e6e6; color: #333333; font-size: 11px; }
"""
