"""WeldOS theme — dark rebuild from Anirudh's new Figma design file
("WeldOS", fileKey SI8eqTFZrnXSvELKkTriZd, 2026-11-10).

Dark Fusion 360-inspired theme throughout:
  * Dark app background (#121417) with dark panels (#2D2D2D) and
    dark card surfaces (#1A1D21)
  * Primary blue #0E70C0 for buttons, active tabs, selected seams
  * Vivid orange #F97316 for the SELECTED weld seam (established
    WeldOS interaction colour), lighter orange #FB923C on hover
  * Green #22C55E for connected / ready / pass, red #DC2626 for
    errors, amber #F59E0B for draft / warnings
  * White headings, muted grey #9AA0A6 secondary text, thin
    #2A2E33 borders, Inter typography, 8px spacing grid

Token provenance: panels #2D2D2D, accent #0E70C0, Inter and the 8px
grid come from the design's build prompt. The remaining values
(app background, card surfaces, borders, muted text, green, amber)
are sampled from the rendered design — they are visual estimates,
NOT exact Figma tokens (Dev Mode is paywalled, so per-element
tokens were unavailable). This is only styling — no logic lives here.
"""

# -- tokens ---------------------------------------------------------------
# Prompt tokens (from the design's build prompt).
ACCENT_BLUE = "#2B6CB0"
LOGO_BLUE = "#2B6CB0"
PANEL_GREY = "#242D38"
# Established WeldOS interaction colours (kept from the light theme).
SELECT_ORANGE = "#F97316"
HOVER_ORANGE = "#FB923C"
# Sampled from the rendered design (visual estimates, not exact tokens).
SELECT_TINT = "#253B53"
SELECT_TINT_SOFT = "#1A2028"
VIEWPORT_BG = "#1A2028"
PREVIEW_BG = "#14181E"
WHITE = "#FFFFFF"
TEXT_DARK = "#FFFFFF"
TEXT_MUTED = "#A9B6C5"
BORDER = "#333F4E"
GREEN = "#22C55E"
RED = "#DC2626"
MESH_GREY = "#A9B6C5"
TABLE_GREY = "#A9B6C5"
EDGE_BLUE = "#2B6CB0"
APP_BG = "#14181E"
CARD_BG = "#1A2028"
AMBER = "#F59E0B"

WELDOS_QSS = """
QMainWindow { background: #14181e; }
QWidget { color: #edf2f7; font-family: "Segoe UI", sans-serif; font-size: 12px; }
QDialog, QMessageBox { background: #1a2028; }
QToolTip { background: #273443; color: #edf2f7; border: 1px solid #4b5d71; padding: 4px 6px; }
QLabel { font-size: 12px; }
QLabel[heading="true"] { font-weight: bold; font-size: 11px; color: #a9b6c5; }
QLabel[eyebrow="true"] { font-size: 11px; font-weight: bold; color: #a9b6c5; }
QLabel[title1="true"] { font-size: 26px; font-weight: 600; color: #edf2f7; }
QLabel[muted="true"] { color: #a9b6c5; }
QStatusBar { background: #1a2028; color: #a9b6c5; font-size: 11px; border-top: 1px solid #333f4e; }

/* Buttons */
QPushButton {
    background: #242d38; border: 1px solid #333f4e; border-radius: 4px;
    padding: 6px 12px; font-size: 12px; color: #edf2f7; min-height: 32px;
}
QPushButton:hover { background: #303d4d; border-color: #53677e; }
QPushButton:pressed:enabled { background: #1c2530; }
QPushButton:focus, QToolButton:focus { border-color: #7aade2; }
QPushButton:disabled { color: #7d8998; background: #1a2028; }
QPushButton[primary="true"] { background: #2b6cb0; color: #edf2f7; border-color: #2b6cb0; }
QPushButton[primary="true"]:hover { background: #317bc5; }
QPushButton[primary="true"]:pressed { background: #22568d; }
QPushButton[primary="true"]:focus { border-color: #a4cefa; }
QPushButton[primary="true"]:disabled { background: #1e3a52; border-color: #1e3a52; color: #a9b6c5; }
QPushButton[outline="true"] { background: #1a2028; border: 1px solid #4a7095; color: #b2d6fa; }

/* Top bar */
QWidget[topBar="true"] { background: #1a2028; border-bottom: 1px solid #333f4e; }
QLabel[logoTile="true"] {
    background: #2b6cb0; color: #edf2f7; font-weight: bold; font-size: 16px;
    border-radius: 4px; padding: 4px 8px;
}
QLabel[appName="true"] { font-weight: bold; font-size: 14px; color: #edf2f7; }
QLabel[docTitle="true"] { font-size: 12px; color: #d1d5db; }
QLabel[online="true"] { color: #22c55e; font-size: 12px; }
QLabel[simulator="true"] { color: #9cc8f1; font-size: 12px; }
QLabel[avatar="true"] {
    background: #2b6cb0; color: #edf2f7; font-weight: bold;
    border-radius: 12px; padding: 4px 8px; font-size: 12px;
}
QMenuBar { background: #1a2028; border: none; font-size: 12px; color: #edf2f7; }
QMenuBar::item:selected { background: #242d38; }
QMenuBar::item:disabled { color: #7d8998; }
QMenu { background: #1a2028; border: 1px solid #333f4e; font-size: 12px; }
QMenu::item:selected { background: #253b53; }
QMenu::item:disabled { color: #7d8998; }

/* Tab bar (Home / CAD / Geometry / Weld Detection / ...) */
QWidget[tabBar="true"] { background: #14181e; border-bottom: 1px solid #333f4e; }
QPushButton[screenTab="true"] {
    background: transparent; border: none; border-bottom: 2px solid transparent;
    padding: 6px 12px; font-size: 12px; color: #bac2cd; border-radius: 0;
}
QPushButton[screenTab="true"]:hover { color: #edf2f7; }
QPushButton[screenTab="true"]:checked { color: #edf2f7; border-bottom-color: #85b8ed; font-weight: bold; }
QLabel[cellBadge="true"] {
    border: 1px solid #363e47; color: #acb8c6; border-radius: 4px;
    padding: 3px 8px; font-size: 11px; font-weight: bold;
}

/* Left icon rail (Home / Projects / Robot Library / Settings) */
QWidget[iconRail="true"] { background: #14181e; border-right: 1px solid #333f4e; }
QToolButton[iconNav="true"] {
    background: transparent; border: none; border-left: 3px solid transparent;
    padding: 10px 6px; font-size: 12px; color: #a9b6c5; border-radius: 0;
}
QToolButton[iconNav="true"]:hover { background: #1a2028; color: #edf2f7; }
QToolButton[iconNav="true"]:checked { background: #1a2028; border-left-color: #85b8ed; color: #edf2f7; font-weight: bold; }

/* Ribbon */
QWidget[ribbon="true"] { background: #1b222b; border-bottom: 1px solid #333f4e; }
QFrame[ribbonGroup="true"] { background: #1b222b; border: none; border-right: 1px solid #333f4e; }
QLabel[ribbonGroupLabel="true"] { font-size: 10px; color: #a9b6c5; }
QPushButton[ribbonButton="true"] {
    background: transparent; border: 1px solid transparent; border-radius: 4px;
    padding: 4px 8px; font-size: 12px; color: #e7ecf1;
}
QPushButton[ribbonButton="true"]:hover { background: #253b53; border-color: #333f4e; }
QPushButton[ribbonButton="true"]:checked { background: #253b53; border-color: #4585bb; color: #b6dcff; }
QPushButton[ribbonButton="true"]:disabled { color: #7d8998; }
QLabel[ribbonPlaceholder="true"] { color: #a9b6c5; font-size: 12px; padding: 18px; }

/* Panels, lists, trees */
QTreeWidget, QListWidget {
    background: #242d38; border: none; font-size: 12px; outline: none;
}
QTreeWidget::item:selected, QListWidget::item:selected {
    background: #253b53; color: #edf2f7; border-left: 3px solid #f97316;
}
QTreeWidget::item:hover:!selected, QListWidget::item:hover:!selected { background: #1a2028; }
QTabWidget::pane { border: 1px solid #333f4e; background: #242d38; }
QTabBar::tab { padding: 8px 14px; background: #1a2028; border: 1px solid #333f4e; font-size: 12px; color: #a9b6c5; }
QTabBar::tab:selected { background: #242d38; border-bottom-color: #242d38; color: #b6dcff; font-weight: 600; }
QFrame[panel="true"] { background: #242d38; }
QWidget[panel="true"] { background: #242d38; }
QLabel[sectionHead="true"] { font-size: 11px; font-weight: bold; color: #a9b6c5; }
QLabel[badgeGreen="true"] { background: #14532d; color: #4ade80; border-radius: 3px; padding: 2px 6px; font-size: 11px; font-weight: bold; }
QLabel[badgeBlue="true"] { background: #1e3a5f; color: #60a5fa; border-radius: 3px; padding: 2px 6px; font-size: 11px; font-weight: bold; }
QLabel[badgeOrange="true"] { background: #431407; color: #fb923c; border-radius: 3px; padding: 2px 6px; font-size: 11px; font-weight: bold; }
QLabel[badgeGrey="true"] { background: #242d38; color: #a9b6c5; border-radius: 3px; padding: 2px 6px; font-size: 11px; font-weight: bold; }
QLabel[badgeRed="true"] { background: #450a0a; color: #f87171; border-radius: 3px; padding: 2px 6px; font-size: 11px; font-weight: bold; }
QLabel[seamChip="true"] {
    background: #1a2028; border: 1px solid #333f4e; border-left: 3px solid #f97316;
    border-radius: 4px; padding: 4px 8px; font-size: 12px; color: #edf2f7;
}
QLabel[hint="true"] { background: #1a2028; color: #a9b6c5; padding: 4px 8px; font-size: 11px; }
QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox {
    background: #1a2028; border: 1px solid #333f4e; border-radius: 4px;
    padding: 5px 8px; font-size: 12px; color: #edf2f7;
}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus {
    border-color: #7aade2;
}
QComboBox QAbstractItemView { background: #1a2028; color: #edf2f7; border: 1px solid #333f4e; selection-background-color: #253b53; }
QSlider::groove:horizontal { height: 4px; background: #333f4e; border-radius: 2px; }
QSlider::handle:horizontal { background: #2b6cb0; width: 14px; height: 14px; margin: -5px 0; border-radius: 7px; }
QProgressBar { border: 1px solid #333f4e; border-radius: 3px; background: #1a2028; height: 8px; text-align: center; color: #a9b6c5; }
QProgressBar::chunk { background: #2b6cb0; }

/* Tables */
QTableWidget {
    background: #1a2028; color: #edf2f7; border: none; font-size: 12px;
    gridline-color: transparent; outline: none;
}
QTableWidget::item:selected { background: #253b53; color: #edf2f7; }
/* The header widget's own background (the area not covered by any
   section, e.g. past the last column or below the last row) defaults
   to white — paint it dark, or tables show a white strip/cell. */
QHeaderView { background: #1a2028; border: none; }
QTableCornerButton::section { background: #1a2028; border: none; }
QHeaderView::section {
    background: #1a2028; color: #a9b6c5; font-size: 11px; text-transform: uppercase;
    border: none; border-bottom: 1px solid #333f4e; padding: 6px 8px;
}

/* Scrollbars */
QScrollBar:vertical { background: #1a2028; width: 10px; border: none; }
QScrollBar::handle:vertical { background: #242d38; border-radius: 5px; min-height: 20px; }
QScrollBar::handle:vertical:hover { background: #3a3a3a; }
QScrollBar:horizontal { background: #1a2028; height: 10px; border: none; }
QScrollBar::handle:horizontal { background: #242d38; border-radius: 5px; min-width: 20px; }
QScrollBar::handle:horizontal:hover { background: #3a3a3a; }
QScrollBar::add-line, QScrollBar::sub-line { border: none; background: none; }

/* Viewport overlays */
QFrame[viewCube="true"] { background: rgba(26, 29, 33, 0.92); border: 1px solid #333f4e; border-radius: 6px; }
QFrame[viewCube="true"] QPushButton { padding: 3px 8px; font-size: 11px; }
QPushButton[viewBtn="true"] {
    background: #242d38; border: 1px solid #333f4e; border-radius: 4px;
    padding: 6px 10px; font-size: 11px; min-width: 34px; color: #edf2f7;
}
QPushButton[viewBtn="true"]:checked { background: #2b6cb0; color: #edf2f7; border-color: #2b6cb0; }
QPushButton[layerChip="true"] {
    background: #242d38; border: 1px solid #333f4e; border-radius: 4px;
    padding: 4px 8px; font-size: 11px; color: #edf2f7;
}
QPushButton[layerChip="true"]:checked { background: #253b53; border-color: #4585bb; color: #b6dcff; }

QLabel[collisionNotice="true"] {
    background: #371d22; color: #ffd7da; border-left: 3px solid #fb7185;
    padding: 8px 10px; font-weight: bold;
}

/* Timeline */
QFrame[timeline="true"] { background: #1a2028; border-top: 1px solid #333f4e; }
QPushButton[transport="true"] { padding: 6px 12px; font-size: 12px; }
QPushButton[speedBtn="true"] {
    background: #242d38; border: 1px solid #333f4e; border-radius: 3px;
    padding: 3px 8px; font-size: 11px; color: #edf2f7;
}
QPushButton[speedBtn="true"]:checked { background: #2b6cb0; color: #edf2f7; border-color: #2b6cb0; }

/* Home screen */
QWidget[homeSidebar="true"] { background: #14181e; }
QPushButton[homeNav="true"] {
    background: transparent; border: none; border-left: 3px solid transparent;
    text-align: left; padding: 8px 12px; font-size: 12px; border-radius: 0; color: #a9b6c5;
}
QPushButton[homeNav="true"]:hover { background: #1a2028; color: #edf2f7; }
QPushButton[homeNav="true"]:checked { background: #1a2028; border-left-color: #85b8ed; color: #edf2f7; font-weight: bold; }
QFrame[actionCard="true"] { background: #1a2028; border: 1px solid #333f4e; border-radius: 6px; }
QFrame[actionCard="true"]:hover { border-color: #2b6cb0; }
QFrame[projectCard="true"] { background: #1a2028; border: 1px solid #333f4e; border-radius: 6px; }
QFrame[projectCard="true"]:hover { border-color: #2b6cb0; }
QFrame[statTile="true"] { background: #1a2028; border: 1px solid #333f4e; border-radius: 6px; }
"""

# Backwards compatibility: the old Fusion-style name.
FUSION_QSS = WELDOS_QSS
