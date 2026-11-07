"""WeldOS theme — rebuilt from Anirudh's Figma Make design
("WeldOS CAD Welding Workspace", 2026-11-06).

The design is a light theme throughout:
  * White top bar (~36 px) with a blue logo tile and dark navy text
  * Light grey (#F4F5F7) tab bar, sidebars and timeline
  * Light blue-grey (#F2F4F7) 3D viewport floor
  * Primary blue #0B6FD6 for buttons, active tabs, selected seams
  * Vivid orange #F97316 for the SELECTED weld seam
  * Pale orange tint #FFF1E3 for selected rows, with an orange edge bar
  * Green #16A34A for online / verified / pass, red #DC2626 for errors

Hex values are pixel-sampled from the rendered design (the Make
file's source tokens were behind Figma sign-in, so exact CSS
variables were not available). This is only styling — no logic
lives here.
"""

# -- tokens, sampled from the design -----------------------------------
ACCENT_BLUE = "#0B6FD6"
LOGO_BLUE = "#4893E0"
SELECT_ORANGE = "#F97316"
HOVER_ORANGE = "#FB923C"
SELECT_TINT = "#FFF1E3"
SELECT_TINT_SOFT = "#FFFAF6"
PANEL_GREY = "#F4F5F7"
VIEWPORT_BG = "#F2F4F7"
PREVIEW_BG = "#F7F8FB"
WHITE = "#FFFFFF"
TEXT_DARK = "#1F2937"
TEXT_MUTED = "#6B7280"
BORDER = "#D9DEE3"
GREEN = "#16A34A"
RED = "#DC2626"
MESH_GREY = "#8895A5"
TABLE_GREY = "#57606B"
EDGE_BLUE = "#0B6FD6"

WELDOS_QSS = """
QMainWindow { background: #f4f5f7; font-family: "Segoe UI", "Inter", sans-serif; }
QWidget { color: #1f2937; }
QLabel { font-size: 12px; }
QLabel[heading="true"] { font-weight: bold; font-size: 11px; color: #6b7280; text-transform: uppercase; }
QLabel[eyebrow="true"] { font-size: 11px; font-weight: bold; color: #6b7280; letter-spacing: 1px; }
QLabel[title1="true"] { font-size: 24px; font-weight: bold; color: #1f2937; }
QLabel[muted="true"] { color: #6b7280; }
QStatusBar { background: #ffffff; color: #1f2937; font-size: 11px; border-top: 1px solid #d9dee3; }

/* Buttons */
QPushButton {
    background: #ffffff; border: 1px solid #d9dee3; border-radius: 4px;
    padding: 6px 12px; font-size: 12px; color: #1f2937;
}
QPushButton:hover { border-color: #0b6fd6; }
QPushButton:disabled { color: #9ca3af; background: #f4f5f7; }
QPushButton[primary="true"] { background: #0b6fd6; color: #ffffff; border-color: #0b6fd6; }
QPushButton[primary="true"]:hover { background: #0a63bd; }
QPushButton[primary="true"]:disabled { background: #9cc8ec; border-color: #9cc8ec; }
QPushButton[outline="true"] { background: #ffffff; border: 1px solid #0b6fd6; color: #0b6fd6; }

/* Top bar */
QWidget[topBar="true"] { background: #ffffff; border-bottom: 1px solid #d9dee3; }
QLabel[logoTile="true"] {
    background: #4893e0; color: #ffffff; font-weight: bold; font-size: 16px;
    border-radius: 4px; padding: 4px 8px;
}
QLabel[appName="true"] { font-weight: bold; font-size: 14px; color: #1f2937; letter-spacing: 1px; }
QLabel[docTitle="true"] { font-size: 12px; color: #374151; }
QLabel[online="true"] { color: #16a34a; font-size: 12px; }
QLabel[simulator="true"] { color: #0b6fd6; font-size: 12px; }
QLabel[avatar="true"] {
    background: #0b6fd6; color: #ffffff; font-weight: bold;
    border-radius: 12px; padding: 4px 8px; font-size: 12px;
}
QMenuBar { background: #ffffff; border: none; font-size: 12px; color: #1f2937; }
QMenuBar::item:selected { background: #f4f5f7; }
QMenuBar::item:disabled { color: #9ca3af; }
QMenu { background: #ffffff; border: 1px solid #d9dee3; font-size: 12px; }
QMenu::item:selected { background: #e8f1fb; }
QMenu::item:disabled { color: #9ca3af; }

/* Tab bar (Home / CAD / Geometry / Weld Detection / ...) */
QWidget[tabBar="true"] { background: #f4f5f7; border-bottom: 1px solid #d9dee3; }
QPushButton[screenTab="true"] {
    background: transparent; border: none; border-bottom: 2px solid transparent;
    padding: 8px 12px; font-size: 12px; color: #4b5563; border-radius: 0;
}
QPushButton[screenTab="true"]:hover { color: #0b6fd6; }
QPushButton[screenTab="true"]:checked { color: #0b6fd6; border-bottom-color: #0b6fd6; font-weight: bold; }
QLabel[cellBadge="true"] {
    border: 1px solid #0b6fd6; color: #0b6fd6; border-radius: 4px;
    padding: 3px 8px; font-size: 11px; font-weight: bold;
}

/* Ribbon */
QWidget[ribbon="true"] { background: #ffffff; border-bottom: 1px solid #d9dee3; }
QFrame[ribbonGroup="true"] { background: #ffffff; border: none; border-right: 1px solid #e5e7eb; }
QLabel[ribbonGroupLabel="true"] { font-size: 10px; color: #9ca3af; }
QPushButton[ribbonButton="true"] {
    background: #ffffff; border: 1px solid transparent; border-radius: 4px;
    padding: 4px 8px; font-size: 11px; color: #1f2937; min-width: 56px;
}
QPushButton[ribbonButton="true"]:hover { background: #e8f1fb; border-color: #d9dee3; }
QPushButton[ribbonButton="true"]:checked { background: #e8f1fb; border-color: #0b6fd6; color: #0b6fd6; }
QPushButton[ribbonButton="true"]:disabled { color: #9ca3af; }
QLabel[ribbonPlaceholder="true"] { color: #6b7280; font-size: 12px; padding: 18px; }

/* Panels, lists, trees */
QTreeWidget, QListWidget {
    background: #ffffff; border: none; font-size: 12px; outline: none;
}
QTreeWidget::item:selected, QListWidget::item:selected {
    background: #fff1e3; color: #1f2937; border-left: 3px solid #f97316;
}
QTreeWidget::item:hover, QListWidget::item:hover { background: #f7f8fb; }
QTabWidget::pane { border: 1px solid #d9dee3; background: #ffffff; }
QTabBar::tab { padding: 6px 12px; background: #f4f5f7; border: 1px solid #d9dee3; font-size: 12px; }
QTabBar::tab:selected { background: #ffffff; border-bottom-color: #ffffff; color: #0b6fd6; font-weight: bold; }
QFrame[panel="true"] { background: #ffffff; }
QWidget[panel="true"] { background: #ffffff; }
QLabel[sectionHead="true"] { font-size: 11px; font-weight: bold; color: #6b7280; text-transform: uppercase; }
QLabel[badgeGreen="true"] { background: #dcfce7; color: #15803d; border-radius: 3px; padding: 2px 6px; font-size: 11px; font-weight: bold; }
QLabel[badgeBlue="true"] { background: #dbeafe; color: #1d4ed8; border-radius: 3px; padding: 2px 6px; font-size: 11px; font-weight: bold; }
QLabel[badgeOrange="true"] { background: #ffedd5; color: #c2410c; border-radius: 3px; padding: 2px 6px; font-size: 11px; font-weight: bold; }
QLabel[badgeGrey="true"] { background: #f3f4f6; color: #4b5563; border-radius: 3px; padding: 2px 6px; font-size: 11px; font-weight: bold; }
QLabel[badgeRed="true"] { background: #fee2e2; color: #b91c1c; border-radius: 3px; padding: 2px 6px; font-size: 11px; font-weight: bold; }
QLabel[seamChip="true"] {
    background: #ffffff; border: 1px solid #d9dee3; border-left: 3px solid #f97316;
    border-radius: 4px; padding: 4px 8px; font-size: 12px;
}
QLabel[hint="true"] { background: #f4f5f7; color: #4b5563; padding: 4px 8px; font-size: 11px; }
QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox {
    background: #ffffff; border: 1px solid #d9dee3; border-radius: 4px;
    padding: 5px 8px; font-size: 12px;
}
QLineEdit:focus, QComboBox:focus { border-color: #0b6fd6; }
QSlider::groove:horizontal { height: 4px; background: #e5e7eb; border-radius: 2px; }
QSlider::handle:horizontal { background: #0b6fd6; width: 14px; height: 14px; margin: -5px 0; border-radius: 7px; }
QProgressBar { border: 1px solid #d9dee3; border-radius: 3px; background: #f4f5f7; height: 8px; text-align: center; }
QProgressBar::chunk { background: #0b6fd6; }

/* Viewport overlays */
QFrame[viewCube="true"] { background: rgba(255, 255, 255, 0.92); border: 1px solid #d9dee3; border-radius: 6px; }
QFrame[viewCube="true"] QPushButton { padding: 3px 8px; font-size: 11px; }
QPushButton[viewBtn="true"] {
    background: #ffffff; border: 1px solid #d9dee3; border-radius: 4px;
    padding: 3px 8px; font-size: 11px; min-width: 34px;
}
QPushButton[viewBtn="true"]:checked { background: #0b6fd6; color: #ffffff; border-color: #0b6fd6; }
QPushButton[layerChip="true"] {
    background: #ffffff; border: 1px solid #d9dee3; border-radius: 10px;
    padding: 3px 10px; font-size: 11px;
}
QPushButton[layerChip="true"]:checked { background: #e8f1fb; border-color: #0b6fd6; color: #0b6fd6; }

/* Timeline */
QFrame[timeline="true"] { background: #f4f5f7; border-top: 1px solid #d9dee3; }
QPushButton[transport="true"] { padding: 4px 10px; font-size: 12px; }
QPushButton[speedBtn="true"] {
    background: #ffffff; border: 1px solid #d9dee3; border-radius: 3px;
    padding: 3px 8px; font-size: 11px;
}
QPushButton[speedBtn="true"]:checked { background: #0b6fd6; color: #ffffff; border-color: #0b6fd6; }

/* Home screen */
QWidget[homeSidebar="true"] { background: #f4f5f7; }
QPushButton[homeNav="true"] {
    background: transparent; border: none; border-left: 3px solid transparent;
    text-align: left; padding: 8px 12px; font-size: 12px; border-radius: 0;
}
QPushButton[homeNav="true"]:hover { background: #e5e7eb; }
QPushButton[homeNav="true"]:checked { background: #ffffff; border-left-color: #0b6fd6; color: #0b6fd6; font-weight: bold; }
QFrame[actionCard="true"] { background: #ffffff; border: 1px solid #d9dee3; border-radius: 6px; }
QFrame[actionCard="true"]:hover { border-color: #0b6fd6; }
QFrame[projectCard="true"] { background: #ffffff; border: 1px solid #d9dee3; border-radius: 6px; }
QFrame[projectCard="true"]:hover { border-color: #0b6fd6; }
QFrame[statTile="true"] { background: #f7f8fb; border: 1px solid #d9dee3; border-radius: 6px; }
"""

# Backwards compatibility: the old Fusion-style name.
FUSION_QSS = WELDOS_QSS
