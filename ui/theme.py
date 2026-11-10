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
ACCENT_BLUE = "#0E70C0"
LOGO_BLUE = "#0E70C0"
PANEL_GREY = "#2D2D2D"
# Established WeldOS interaction colours (kept from the light theme).
SELECT_ORANGE = "#F97316"
HOVER_ORANGE = "#FB923C"
# Sampled from the rendered design (visual estimates, not exact tokens).
SELECT_TINT = "#1E2A35"
SELECT_TINT_SOFT = "#1A1D21"
VIEWPORT_BG = "#1A1D21"
PREVIEW_BG = "#121417"
WHITE = "#FFFFFF"
TEXT_DARK = "#FFFFFF"
TEXT_MUTED = "#9AA0A6"
BORDER = "#2A2E33"
GREEN = "#22C55E"
RED = "#DC2626"
MESH_GREY = "#9AA0A6"
TABLE_GREY = "#9AA0A6"
EDGE_BLUE = "#0E70C0"
APP_BG = "#121417"
CARD_BG = "#1A1D21"
AMBER = "#F59E0B"

WELDOS_QSS = """
QMainWindow { background: #121417; font-family: "Inter", "Segoe UI", sans-serif; }
QWidget { color: #ffffff; }
QLabel { font-size: 12px; }
QLabel[heading="true"] { font-weight: bold; font-size: 11px; color: #9aa0a6; text-transform: uppercase; }
QLabel[eyebrow="true"] { font-size: 11px; font-weight: bold; color: #9aa0a6; letter-spacing: 1px; }
QLabel[title1="true"] { font-size: 24px; font-weight: bold; color: #ffffff; }
QLabel[muted="true"] { color: #9aa0a6; }
QStatusBar { background: #1a1d21; color: #9aa0a6; font-size: 11px; border-top: 1px solid #2a2e33; }

/* Buttons */
QPushButton {
    background: #2d2d2d; border: 1px solid #2a2e33; border-radius: 4px;
    padding: 6px 12px; font-size: 12px; color: #ffffff; min-height: 32px;
}
QPushButton:hover { border-color: #0e70c0; }
QPushButton:disabled { color: #6b7280; background: #1a1d21; }
QPushButton[primary="true"] { background: #0e70c0; color: #ffffff; border-color: #0e70c0; }
QPushButton[primary="true"]:hover { background: #0d63a8; }
QPushButton[primary="true"]:disabled { background: #1e3a52; border-color: #1e3a52; color: #9aa0a6; }
QPushButton[outline="true"] { background: #1a1d21; border: 1px solid #0e70c0; color: #0e70c0; }

/* Top bar */
QWidget[topBar="true"] { background: #1a1d21; border-bottom: 1px solid #2a2e33; }
QLabel[logoTile="true"] {
    background: #0e70c0; color: #ffffff; font-weight: bold; font-size: 16px;
    border-radius: 4px; padding: 4px 8px;
}
QLabel[appName="true"] { font-weight: bold; font-size: 14px; color: #ffffff; letter-spacing: 1px; }
QLabel[docTitle="true"] { font-size: 12px; color: #d1d5db; }
QLabel[online="true"] { color: #22c55e; font-size: 12px; }
QLabel[simulator="true"] { color: #0e70c0; font-size: 12px; }
QLabel[avatar="true"] {
    background: #0e70c0; color: #ffffff; font-weight: bold;
    border-radius: 12px; padding: 4px 8px; font-size: 12px;
}
QMenuBar { background: #1a1d21; border: none; font-size: 12px; color: #ffffff; }
QMenuBar::item:selected { background: #2d2d2d; }
QMenuBar::item:disabled { color: #6b7280; }
QMenu { background: #1a1d21; border: 1px solid #2a2e33; font-size: 12px; }
QMenu::item:selected { background: #1e2a35; }
QMenu::item:disabled { color: #6b7280; }

/* Tab bar (Home / CAD / Geometry / Weld Detection / ...) */
QWidget[tabBar="true"] { background: #121417; border-bottom: 1px solid #2a2e33; }
QPushButton[screenTab="true"] {
    background: transparent; border: none; border-bottom: 2px solid transparent;
    padding: 10px 14px; font-size: 12px; color: #9aa0a6; border-radius: 0;
}
QPushButton[screenTab="true"]:hover { color: #ffffff; }
QPushButton[screenTab="true"]:checked { color: #ffffff; border-bottom-color: #0e70c0; font-weight: bold; }
QLabel[cellBadge="true"] {
    border: 1px solid #0e70c0; color: #0e70c0; border-radius: 4px;
    padding: 3px 8px; font-size: 11px; font-weight: bold;
}

/* Left icon rail (Home / Projects / Robot Library / Settings) */
QWidget[iconRail="true"] { background: #121417; border-right: 1px solid #2a2e33; }
QToolButton[iconNav="true"] {
    background: transparent; border: none; border-left: 3px solid transparent;
    padding: 10px 6px; font-size: 12px; color: #9aa0a6; border-radius: 0;
}
QToolButton[iconNav="true"]:hover { background: #1a1d21; color: #ffffff; }
QToolButton[iconNav="true"]:checked { background: #1a1d21; border-left-color: #0e70c0; color: #ffffff; font-weight: bold; }

/* Ribbon */
QWidget[ribbon="true"] { background: #2d2d2d; border-bottom: 1px solid #2a2e33; }
QFrame[ribbonGroup="true"] { background: #2d2d2d; border: none; border-right: 1px solid #2a2e33; }
QLabel[ribbonGroupLabel="true"] { font-size: 10px; color: #9aa0a6; }
QPushButton[ribbonButton="true"] {
    background: #2d2d2d; border: 1px solid transparent; border-radius: 4px;
    padding: 6px 8px; font-size: 11px; color: #ffffff; min-width: 64px; min-height: 56px;
}
QPushButton[ribbonButton="true"]:hover { background: #1e2a35; border-color: #2a2e33; }
QPushButton[ribbonButton="true"]:checked { background: #1e2a35; border-color: #0e70c0; color: #0e70c0; }
QPushButton[ribbonButton="true"]:disabled { color: #6b7280; }
QLabel[ribbonPlaceholder="true"] { color: #9aa0a6; font-size: 12px; padding: 18px; }

/* Panels, lists, trees */
QTreeWidget, QListWidget {
    background: #2d2d2d; border: none; font-size: 12px; outline: none;
}
QTreeWidget::item:selected, QListWidget::item:selected {
    background: #1e2a35; color: #ffffff; border-left: 3px solid #f97316;
}
QTreeWidget::item:hover, QListWidget::item:hover { background: #1a1d21; }
QTabWidget::pane { border: 1px solid #2a2e33; background: #2d2d2d; }
QTabBar::tab { padding: 8px 14px; background: #1a1d21; border: 1px solid #2a2e33; font-size: 12px; color: #9aa0a6; }
QTabBar::tab:selected { background: #2d2d2d; border-bottom-color: #2d2d2d; color: #0e70c0; font-weight: bold; }
QFrame[panel="true"] { background: #2d2d2d; }
QWidget[panel="true"] { background: #2d2d2d; }
QLabel[sectionHead="true"] { font-size: 11px; font-weight: bold; color: #9aa0a6; text-transform: uppercase; }
QLabel[badgeGreen="true"] { background: #14532d; color: #4ade80; border-radius: 3px; padding: 2px 6px; font-size: 11px; font-weight: bold; }
QLabel[badgeBlue="true"] { background: #1e3a5f; color: #60a5fa; border-radius: 3px; padding: 2px 6px; font-size: 11px; font-weight: bold; }
QLabel[badgeOrange="true"] { background: #431407; color: #fb923c; border-radius: 3px; padding: 2px 6px; font-size: 11px; font-weight: bold; }
QLabel[badgeGrey="true"] { background: #2d2d2d; color: #9aa0a6; border-radius: 3px; padding: 2px 6px; font-size: 11px; font-weight: bold; }
QLabel[badgeRed="true"] { background: #450a0a; color: #f87171; border-radius: 3px; padding: 2px 6px; font-size: 11px; font-weight: bold; }
QLabel[seamChip="true"] {
    background: #1a1d21; border: 1px solid #2a2e33; border-left: 3px solid #f97316;
    border-radius: 4px; padding: 4px 8px; font-size: 12px; color: #ffffff;
}
QLabel[hint="true"] { background: #1a1d21; color: #9aa0a6; padding: 4px 8px; font-size: 11px; }
QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox {
    background: #1a1d21; border: 1px solid #2a2e33; border-radius: 4px;
    padding: 5px 8px; font-size: 12px; color: #ffffff;
}
QLineEdit:focus, QComboBox:focus { border-color: #0e70c0; }
QComboBox QAbstractItemView { background: #1a1d21; color: #ffffff; border: 1px solid #2a2e33; selection-background-color: #1e2a35; }
QSlider::groove:horizontal { height: 4px; background: #2a2e33; border-radius: 2px; }
QSlider::handle:horizontal { background: #0e70c0; width: 14px; height: 14px; margin: -5px 0; border-radius: 7px; }
QProgressBar { border: 1px solid #2a2e33; border-radius: 3px; background: #1a1d21; height: 8px; text-align: center; color: #9aa0a6; }
QProgressBar::chunk { background: #0e70c0; }

/* Tables */
QTableWidget {
    background: #1a1d21; color: #ffffff; border: none; font-size: 12px;
    gridline-color: transparent; outline: none;
}
QTableWidget::item:selected { background: #1e2a35; color: #ffffff; }
/* The header widget's own background (the area not covered by any
   section, e.g. past the last column or below the last row) defaults
   to white — paint it dark, or tables show a white strip/cell. */
QHeaderView { background: #1a1d21; border: none; }
QTableCornerButton::section { background: #1a1d21; border: none; }
QHeaderView::section {
    background: #1a1d21; color: #9aa0a6; font-size: 11px; text-transform: uppercase;
    border: none; border-bottom: 1px solid #2a2e33; padding: 6px 8px;
}

/* Scrollbars */
QScrollBar:vertical { background: #1a1d21; width: 10px; border: none; }
QScrollBar::handle:vertical { background: #2d2d2d; border-radius: 5px; min-height: 20px; }
QScrollBar::handle:vertical:hover { background: #3a3a3a; }
QScrollBar:horizontal { background: #1a1d21; height: 10px; border: none; }
QScrollBar::handle:horizontal { background: #2d2d2d; border-radius: 5px; min-width: 20px; }
QScrollBar::handle:horizontal:hover { background: #3a3a3a; }
QScrollBar::add-line, QScrollBar::sub-line { border: none; background: none; }

/* Viewport overlays */
QFrame[viewCube="true"] { background: rgba(26, 29, 33, 0.92); border: 1px solid #2a2e33; border-radius: 6px; }
QFrame[viewCube="true"] QPushButton { padding: 3px 8px; font-size: 11px; }
QPushButton[viewBtn="true"] {
    background: #2d2d2d; border: 1px solid #2a2e33; border-radius: 4px;
    padding: 6px 10px; font-size: 11px; min-width: 34px; color: #ffffff;
}
QPushButton[viewBtn="true"]:checked { background: #0e70c0; color: #ffffff; border-color: #0e70c0; }
QPushButton[layerChip="true"] {
    background: #2d2d2d; border: 1px solid #2a2e33; border-radius: 10px;
    padding: 6px 12px; font-size: 11px; color: #ffffff;
}
QPushButton[layerChip="true"]:checked { background: #1e2a35; border-color: #0e70c0; color: #0e70c0; }

/* Timeline */
QFrame[timeline="true"] { background: #1a1d21; border-top: 1px solid #2a2e33; }
QPushButton[transport="true"] { padding: 6px 12px; font-size: 12px; }
QPushButton[speedBtn="true"] {
    background: #2d2d2d; border: 1px solid #2a2e33; border-radius: 3px;
    padding: 3px 8px; font-size: 11px; color: #ffffff;
}
QPushButton[speedBtn="true"]:checked { background: #0e70c0; color: #ffffff; border-color: #0e70c0; }

/* Home screen */
QWidget[homeSidebar="true"] { background: #121417; }
QPushButton[homeNav="true"] {
    background: transparent; border: none; border-left: 3px solid transparent;
    text-align: left; padding: 8px 12px; font-size: 12px; border-radius: 0; color: #9aa0a6;
}
QPushButton[homeNav="true"]:hover { background: #1a1d21; color: #ffffff; }
QPushButton[homeNav="true"]:checked { background: #1a1d21; border-left-color: #0e70c0; color: #ffffff; font-weight: bold; }
QFrame[actionCard="true"] { background: #1a1d21; border: 1px solid #2a2e33; border-radius: 6px; }
QFrame[actionCard="true"]:hover { border-color: #0e70c0; }
QFrame[projectCard="true"] { background: #1a1d21; border: 1px solid #2a2e33; border-radius: 6px; }
QFrame[projectCard="true"]:hover { border-color: #0e70c0; }
QFrame[statTile="true"] { background: #1a1d21; border: 1px solid #2a2e33; border-radius: 6px; }
"""

# Backwards compatibility: the old Fusion-style name.
FUSION_QSS = WELDOS_QSS
