"""WeldOS icon helper — bundled Lucide icons, no runtime dependency.

Icons are plain SVG files in ``ui/icons/`` (Lucide, ISC licence — see
``ui/icons/README.md``). They are bundled with the app: nothing is
fetched from the network at runtime and no icon font / qtawesome is
needed.

Dark-theme note: Lucide SVGs ship with ``stroke="currentColor"``,
which Qt's QSvgRenderer renders as black — invisible on the dark
panels (#2D2D2D). The bundled files were therefore recoloured at
download time to ``stroke="#E8EAED"`` (light grey). :func:`icon` /
:func:`pixmap` render the SVG through QSvgRenderer, recolouring the
stroke before rendering.

Colour (2026-11-10, user feedback: "Add some colorful icons, these
are quite dull and mixing in background"): a plain light-grey icon
on every button looked dull and washed out on the dark panels, so
every icon now carries a semantic colour from the palette below
(see :data:`ICON_BLUE` … :data:`ICON_GREY`, :data:`ICON_COLORS`
and :data:`ICON_NAME_COLORS`). One colour per meaning, reused
everywhere that meaning appears — blue for file/open, teal for
detect/search, orange for pick/select and welding, green for
confirm/go/play, red for clear/destructive, purple for robot/move,
amber for measure/material/info, pink for location/learn, grey for
plain navigation. :func:`icon_for` picks the label's colour
automatically, and :func:`icon` / :func:`pixmap` pick the icon
name's colour when no colour is passed, so existing call sites get
colour for free; pass ``color=`` explicitly only to override.
The stroke is also thickened at render time from 2 to 2.5 px
(:data:`STROKE_WIDTH`) so the coloured outlines read at 32 px —
the bundled files stay pristine.

Usage (for the worker applying icons across the app)::

    from ui.icons import icon, pixmap

    btn = QPushButton("Import CAD")
    btn.setIcon(icon("folder-open"))          # blue, 24 px
    btn.setIconSize(icon_qsize(BUTTON_ICON_SIZE))

    # A button whose current label maps to an icon (and its colour):
    btn.setIcon(icon_for("Import CAD"))

    # An explicit override (e.g. white on a blue tile):
    label.setPixmap(pixmap("plus", 40, color="#FFFFFF"))

Missing files are a soft failure: :func:`icon` returns a null QIcon
(and logs the name once) instead of raising, so one missing icon
never breaks a screen. Use :func:`available` / :func:`names` to
check what is bundled.
"""

from __future__ import annotations

import logging
from pathlib import Path

from PySide6.QtCore import QByteArray, QSize, Qt
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtSvg import QSvgRenderer

log = logging.getLogger(__name__)

ICON_DIR = Path(__file__).resolve().parent / "icons"

#: Colour baked into every bundled SVG (light grey, reads on #2D2D2D).
DEFAULT_COLOR = "#E8EAED"
#: WeldOS accent blue.
ACCENT_COLOR = "#0E70C0"

# ---------------------------------------------------------------------------
# Colour palette (2026-11-10, user feedback: icons were dull and
# blended into the dark background). Eight saturated colours plus a
# neutral grey, all chosen to stay readable on #2D2D2D / #1A1D21
# (light, high-chroma variants — not the dark base hues). Meanings:
#   BLUE    file / open / import / export / primary path — the brand
#           colour family (accent #0E70C0, icon blue #8BB7EB).
#   GREEN   confirm / apply / verify / go / play / simulate / success.
#   ORANGE  pick / select (edges, faces, seams) and welding — matches
#           the selected-seam orange (#F97316) family.
#   AMBER   measure / material / edit / reset / info.
#   PURPLE  robot and moving things (robot, move, jog, base).
#   TEAL    detect / search / scan, views and workflow.
#   PINK    location / target and learn / documentation.
#   RED     clear / delete / close / record / collision — destructive
#           or warning.
#   GREY    plain navigation (back / next / chevrons / lists) and
#           settings — the only non-chromatic icon colour, so the
#           colourful actions stand out.
# ---------------------------------------------------------------------------
ICON_BLUE = "#8BB7EB"
ICON_GREEN = "#8CC8AA"
ICON_ORANGE = "#E5A878"
ICON_AMBER = "#D9BA82"
ICON_PURPLE = "#A8B5D5"
ICON_TEAL = "#88BBC1"
ICON_PINK = "#B7AAC8"
ICON_RED = "#E88F93"
ICON_GREY = "#AAB6C3"
#: White — for icons sitting on a primary blue button (background
#: #0E70C0). A coloured icon on blue washes out (e.g. blue folder
#: on the blue Browse button), so primary buttons always use white
#: icons; pass ``color=ICON_ON_PRIMARY`` at those call sites.
ICON_ON_PRIMARY = "#FFFFFF"

# Use Lucide’s standard stroke for a consistent outline at every size.
STROKE_WIDTH = "2"

# ---------------------------------------------------------------------------
# Icon size scale (2026-11-10, user feedback: "Icons are quite small,
# I want them to be big for easy to read view").
# Every surface in the app must use one of these constants — never a
# scattered QSize literal — so the scale can be tuned in one place.
# Old sizes were 16–22 px; the new scale is roughly 1.5x–2x bigger.
# :func:`icon` renders the SVG at 64 px internally (or *size* if
# larger), so these sizes stay crisp. Buttons using a size must also
# be tall / padded enough to fit it — see ui/theme.py QSS and the
# per-widget minimum heights in the UI code; a bigger icon in a
# 16 px-high button clips.
# ---------------------------------------------------------------------------
#: Ribbon buttons (CAD / Path Generation / Simulation / Robot).
RIBBON_ICON_SIZE = 32
#: Workspace tab bar (Home / CAD / Path Generation / Simulation /
#: Robot) and the right-panel tabs (Properties / Welding / Robot).
TAB_ICON_SIZE = 28
#: Left icon rail (Home / Projects / Robot Library / Settings).
RAIL_ICON_SIZE = 32
#: Ordinary buttons: right-panel actions, Flow wizard, Home /
#: Projects / Robot Library / Settings screens, dialogs, view
#: controls (Iso / Front / Top / Right / Fit) and layer chips.
BUTTON_ICON_SIZE = 24
#: Timeline transport buttons (play / skip / loop / collapse) and
#: other primary icon-only controls.
TRANSPORT_ICON_SIZE = 28
#: Smallest icons in the app: Browser tree eye icons, Flow step
#: check marks, step up/down arrows, inline status marks.
SMALL_ICON_SIZE = 20


def icon_qsize(size: int) -> QSize:
    """``QSize(size, size)`` — the one way to build an icon size."""
    return QSize(size, size)

# Colours that may appear in a bundled SVG; all are replaced when a
# different colour is requested.
_RECOLOURABLE = (DEFAULT_COLOR, "currentColor")

_cache: dict[tuple[str, int, str], QIcon] = {}
_warned: set[str] = set()

# ---------------------------------------------------------------------------
# Button label -> bundled icon name.
# Built from the emoji/glyph audit of ui/*.py + main.py (2026-11-10).
# Pruned 2026-11-10 (item 5): Geometry / Optimization tabs and the
# removed Labels / Align / Section / Geometry-placeholder entries —
# their buttons no longer exist, so their mappings were deleted
# rather than left pointing at dead labels.
# every ribbon button, tab, Home/Projects/Robot Library control,
# Flow wizard button, timeline transport button and Browser/viewport
# control in the dark rebuild maps to one entry here. The applying
# worker should use these names; add new icons to ui/icons/ first
# (same Lucide set — do not mix sets) and extend this dict.
# ---------------------------------------------------------------------------
BUTTON_ICONS: dict[str, str] = {
    # Icon rail / workspace tabs
    "Home": "house",
    "Projects": "folder",
    "Robot Library": "bot",
    "Settings": "settings",
    "CAD": "box",
    "Path Generation": "route",
    "Simulation": "play",
    "Robot": "bot",
    # Right panel tabs
    "Properties": "sliders-horizontal",
    "Welding": "flame",
    # CAD ribbon
    "Import CAD": "folder-open",
    "Load Sample": "puzzle",
    "Auto Detect": "scan-search",
    "Pick Edge": "hexagon",
    "Pick Face": "square",
    "Pick Face": "square",
    "Pick Face": "square",
    "Pick Face": "square",
    "Edge": "hexagon",
    "Trajectory": "spline",
    "Select All": "square-check-big",
    "Clear": "x",
    "Seam Type": "layers",
    "Verify": "clipboard-check",
    "Move Model": "move",
    "Measure": "ruler",
    "Material": "package",
    "Face": "square",
    # Path Generation ribbon
    "Generate Path": "route",
    "Sequence": "list-ordered",
    "Torch Angle": "angle",
    "Lead In/Out": "corner-up-right",
    "Weave": "waves-horizontal",
    # Simulation ribbon
    "Simulate": "play",
    "Reset": "rotate-ccw",
    "Record": "circle-dot",
    "Collision Check": "triangle-exclamation-point",
    "Reach Map": "map-pin",
    "Full Simulation": "chart-column",
    # (Optimisation tab removed 2026-11-10, feedback item 3 —
    # its entries were pruned with the tab.)
    # Robot ribbon
    "Select Robot": "bot",
    "Reposition Base": "locate-fixed",
    "Place Base": "crosshair",
    "TCP": "target",
    "Weld Parameters": "flame",
    "Jog": "joystick",
    "Deploy": "rocket",
    # Top bar / misc chrome
    "Workflow screens": "chevron-down",
    "Search": "search",
    "New Project": "plus",
    "New project": "folder-plus",
    "Open Project": "folder",
    "View all": "chevron-right",
    "Learn": "book-open",
    "Grid": "layout-grid",
    "List": "list",
    "Use selected": "check",
    "Return home": "arrow-left",
    "Back": "arrow-left",
    "Next": "arrow-right",
    "Browse": "folder-open",
    "Up": "arrow-up",
    "Down": "arrow-down",
    "Save": "save",
    "Edit": "pencil",
    "Export": "download",
    "Export edge points CSV": "download",
    "Export job": "file-text",
    "Preview points": "mouse-pointer-click",
    "Loop": "repeat",
    "Info": "info",
    "Close": "x",
    "Flow": "workflow",
    # Timeline transport (icon-only buttons)
    "Start": "skip-back",
    "Previous": "chevron-left",
    "Play": "play",
    "Pause": "pause",
    "Next step": "chevron-right",
    "End": "skip-forward",
    # Browser / viewport
    "Visible": "eye",
    "Hidden": "eye-off",
    # Flow wizard / dialogs / right panel / viewport (item 5)
    "Apply settings": "check",
    "Run detection": "scan-search",
    "Regenerate path": "rotate-ccw",
    "Re-run check": "rotate-ccw",
    "Test connection": "circle-dot",
    "Export file": "download",
    "Deploy to robot": "rocket",
    "Deploy": "rocket",
    "Export job…": "file-text",
    "Export edge points CSV…": "download",
    "Preview points (every 2 mm)": "mouse-pointer-click",
    "Dry run — robot only, torch OFF": "play",
    "Apply move": "check",
    "Reset move": "rotate-ccw",
    "Iso": "box",
    "Front": "square",
    "Top": "arrow-up",
    "Right": "arrow-right",
    "Fit": "scan-search",
    "Workpiece": "box",
    "Weld seams": "hexagon",
    "Trajectories": "spline",
    "Labels": "tag",
    "Fixtures": "package",
    "Collisions": "triangle-exclamation-point",
    "Export Robot Program": "download",
    "Fit to Window": "scan-search",
    "Detect Welds": "scan-search",
    "Generate Paths": "route",
    "Measure": "ruler",
    "Controller Connections": "circle-dot",
    "Documentation": "book-open",
    "Keyboard Shortcuts": "info",
    "About WeldOS": "info",
    "Preferences": "settings",
}


# ---------------------------------------------------------------------------
# Icon name -> semantic colour. Used by icon() / pixmap() when no
# colour is passed, so every direct call site gets colour for free.
# One colour per icon name; where the same icon means different
# things on different buttons, icon_for() (label mapping below)
# wins — see "Generate Path" (blue) vs "Path Generation" (teal),
# both using the "route" icon.
# ---------------------------------------------------------------------------
ICON_NAME_COLORS: dict[str, str] = {
    # File / open / export
    "folder": ICON_BLUE, "folder-open": ICON_BLUE,
    "folder-plus": ICON_BLUE, "download": ICON_BLUE,
    "file-text": ICON_BLUE, "route": ICON_BLUE,
    # Confirm / go / play / success
    "check": ICON_GREEN, "square-check-big": ICON_GREEN,
    "clipboard-check": ICON_GREEN, "play": ICON_GREEN,
    "skip-back": ICON_GREEN, "repeat": ICON_GREEN,
    # Pick / select / weld
    "hexagon": ICON_ORANGE, "square": ICON_ORANGE,
    "flame": ICON_ORANGE, "angle": ICON_ORANGE,
    "waves-horizontal": ICON_ORANGE, "mouse-pointer-click": ICON_ORANGE,
    "box": ICON_ORANGE,
    # Measure / material / edit / reset / info
    "ruler": ICON_AMBER, "package": ICON_AMBER, "layers": ICON_AMBER,
    "pencil": ICON_AMBER, "rotate-ccw": ICON_AMBER, "info": ICON_AMBER,
    "timer": ICON_AMBER,
    # Robot / move
    "bot": ICON_PURPLE, "move": ICON_PURPLE, "joystick": ICON_PURPLE,
    "locate-fixed": ICON_PURPLE, "crosshair": ICON_PURPLE,
    "orbit": ICON_PURPLE,
    # Detect / search / views / workflow
    "scan-search": ICON_TEAL, "search": ICON_TEAL, "spline": ICON_TEAL,
    "corner-up-right": ICON_TEAL, "workflow": ICON_TEAL,
    "circle-dot": ICON_TEAL, "sliders-horizontal": ICON_TEAL,
    # Location / learn
    "map-pin": ICON_PINK, "target": ICON_PINK, "book-open": ICON_PINK,
    "puzzle": ICON_PINK,
    # Destructive / warning
    "x": ICON_RED, "triangle-exclamation-point": ICON_RED,
    "octagon-exclamation-point": ICON_RED, "scissors": ICON_RED,
    # Navigation / settings (neutral)
    "house": ICON_BLUE, "chevron-down": ICON_GREY,
    "chevron-left": ICON_GREY, "chevron-right": ICON_GREY,
    "arrow-left": ICON_GREY, "arrow-right": ICON_GREY,
    "arrow-up": ICON_GREY, "arrow-down": ICON_GREY,
    "arrow-left-right": ICON_GREY, "arrow-up-down": ICON_GREY,
    "list": ICON_GREY, "list-ordered": ICON_GREY,
    "layout-grid": ICON_GREY, "settings": ICON_GREY,
    "skip-forward": ICON_GREY, "plus": ICON_GREEN, "save": ICON_GREEN,
    "rocket": ICON_GREEN, "chart-column": ICON_GREEN,
    "pause": ICON_AMBER, "eye": ICON_GREEN, "eye-off": ICON_RED,
    "gauge": ICON_TEAL, "shapes": ICON_ORANGE, "bandage": ICON_RED,
    "mirror-rectangular": ICON_PURPLE, "align-center-horizontal": ICON_PURPLE,
    "tag": ICON_AMBER, "sparkles": ICON_PINK, "circle": ICON_GREY,
}

# ---------------------------------------------------------------------------
# Button label -> semantic colour. Same keys as BUTTON_ICONS; every
# label must have an entry here. Wins over ICON_NAME_COLORS in
# icon_for() — the label knows what the button does, the icon name
# does not (e.g. "route" is blue for "Generate Path" but teal for
# the "Path Generation" tab; "square" is orange for "Pick Face"
# but teal for the "Front" view button).
# ---------------------------------------------------------------------------
ICON_COLORS: dict[str, str] = {
    # Icon rail / workspace tabs — one distinct colour per tab.
    "Home": ICON_BLUE,
    "Projects": ICON_BLUE,
    "Robot Library": ICON_PURPLE,
    "Settings": ICON_GREY,
    "CAD": ICON_ORANGE,
    "Path Generation": ICON_TEAL,
    "Simulation": ICON_GREEN,
    "Robot": ICON_PURPLE,
    # Right panel tabs (set with icon("sliders-horizontal") etc. in
    # main_window.py, so these match the icon-name colours).
    "Properties": ICON_TEAL,
    "Welding": ICON_ORANGE,
    # CAD ribbon
    "Import CAD": ICON_BLUE,
    "Load Sample": ICON_PINK,
    "Auto Detect": ICON_TEAL,
    "Pick Edge": ICON_ORANGE,
    "Pick Face": ICON_ORANGE,
    "Edge": ICON_ORANGE,
    "Trajectory": ICON_TEAL,
    "Select All": ICON_GREEN,
    "Clear": ICON_RED,
    "Seam Type": ICON_AMBER,
    "Verify": ICON_GREEN,
    "Move Model": ICON_PURPLE,
    "Measure": ICON_AMBER,
    "Material": ICON_AMBER,
    "Face": ICON_ORANGE,
    # Path Generation ribbon
    "Generate Path": ICON_BLUE,
    "Sequence": ICON_GREY,
    "Torch Angle": ICON_ORANGE,
    "Lead In/Out": ICON_TEAL,
    "Weave": ICON_ORANGE,
    # Simulation ribbon
    "Simulate": ICON_GREEN,
    "Reset": ICON_AMBER,
    "Record": ICON_RED,
    "Collision Check": ICON_RED,
    "Reach Map": ICON_PINK,
    "Full Simulation": ICON_GREEN,
    # Robot ribbon
    "Select Robot": ICON_PURPLE,
    "Reposition Base": ICON_PURPLE,
    "Place Base": ICON_PURPLE,
    "TCP": ICON_PINK,
    "Weld Parameters": ICON_ORANGE,
    "Jog": ICON_PURPLE,
    "Deploy": ICON_GREEN,
    # Top bar / misc chrome
    "Workflow screens": ICON_GREY,
    "Search": ICON_TEAL,
    "New Project": ICON_GREEN,
    "New project": ICON_GREEN,
    "Open Project": ICON_BLUE,
    "View all": ICON_GREY,
    "Learn": ICON_PINK,
    "Grid": ICON_GREY,
    "List": ICON_GREY,
    "Use selected": ICON_GREEN,
    "Return home": ICON_GREY,
    "Back": ICON_GREY,
    "Next": ICON_GREY,
    "Browse": ICON_BLUE,
    "Up": ICON_GREY,
    "Down": ICON_GREY,
    "Save": ICON_GREEN,
    "Edit": ICON_AMBER,
    "Export": ICON_BLUE,
    "Export edge points CSV": ICON_BLUE,
    "Export job": ICON_BLUE,
    "Preview points": ICON_ORANGE,
    "Loop": ICON_GREEN,
    "Info": ICON_AMBER,
    "Close": ICON_RED,
    "Flow": ICON_TEAL,
    # Timeline transport (icon-only buttons)
    "Start": ICON_GREEN,
    "Previous": ICON_GREY,
    "Play": ICON_GREEN,
    "Pause": ICON_AMBER,
    "Next step": ICON_GREY,
    "End": ICON_GREY,
    # Browser / viewport
    "Visible": ICON_GREEN,
    "Hidden": ICON_RED,
    # Flow wizard / dialogs / right panel / viewport
    "Apply settings": ICON_GREEN,
    "Run detection": ICON_TEAL,
    "Regenerate path": ICON_BLUE,
    "Re-run check": ICON_GREEN,
    "Test connection": ICON_TEAL,
    "Export file": ICON_BLUE,
    "Deploy to robot": ICON_GREEN,
    "Export job…": ICON_BLUE,
    "Export edge points CSV…": ICON_BLUE,
    "Preview points (every 2 mm)": ICON_ORANGE,
    "Dry run — robot only, torch OFF": ICON_GREEN,
    "Apply move": ICON_GREEN,
    "Reset move": ICON_AMBER,
    "Iso": ICON_TEAL,
    "Front": ICON_TEAL,
    "Top": ICON_TEAL,
    "Right": ICON_TEAL,
    "Fit": ICON_TEAL,
    "Workpiece": ICON_ORANGE,
    "Weld seams": ICON_ORANGE,
    "Trajectories": ICON_TEAL,
    "Labels": ICON_GREY,
    "Fixtures": ICON_AMBER,
    "Collisions": ICON_RED,
    "Export Robot Program": ICON_BLUE,
    "Fit to Window": ICON_TEAL,
    "Detect Welds": ICON_TEAL,
    "Generate Paths": ICON_BLUE,
    "Controller Connections": ICON_TEAL,
    "Documentation": ICON_PINK,
    "Keyboard Shortcuts": ICON_AMBER,
    "About WeldOS": ICON_AMBER,
    "Preferences": ICON_GREY,
}


def svg_path(name: str) -> Path:
    """Filesystem path of the bundled SVG for *name* (``<name>.svg``)."""
    return ICON_DIR / f"{name}.svg"


def available(name: str) -> bool:
    """True if a bundled SVG exists for *name*."""
    return svg_path(name).is_file()


def names() -> list[str]:
    """Sorted names of all bundled icons (file stems of ``ui/icons/*.svg``)."""
    return sorted(p.stem for p in ICON_DIR.glob("*.svg"))


def _resolve_color(name: str, color: str | None) -> str:
    """Colour to render *name* in: explicit *color* wins, else the
    icon name's semantic colour, else the default light grey."""
    if color is not None:
        return color
    return ICON_NAME_COLORS.get(name, DEFAULT_COLOR)


def _svg_data(name: str, color: str | None = None) -> bytes | None:
    """Raw SVG bytes for *name*, recoloured to *color* (or None if missing).

    With no colour given, the icon name's semantic colour is used
    (see :data:`ICON_NAME_COLORS`). The bundled stroke width is preserved.
    The recolour replaces every baked-in ``#E8EAED`` / ``currentColor``
    occurrence, which covers the ``stroke`` and the one filled dot
    (``circle-dot``'s ``fill``).
    """
    path = svg_path(name)
    if not path.is_file():
        if name not in _warned:
            _warned.add(name)
            log.warning("WeldOS icon missing: %s (looked for %s)", name, path)
        return None
    resolved = _resolve_color(name, color)
    data = path.read_text(encoding="utf-8")
    if resolved != DEFAULT_COLOR:
        for old in _RECOLOURABLE:
            data = data.replace(old, resolved)
    return data.encode("utf-8")


def pixmap(name: str, size: int = 24, color: str | None = None) -> QPixmap:
    """Render the bundled icon *name* as a ``size`` x ``size`` QPixmap.

    With no colour given, the icon name's semantic colour is used.
    Returns a null QPixmap if the icon file is missing or unparsable.
    """
    data = _svg_data(name, color)
    if data is None:
        return QPixmap()
    renderer = QSvgRenderer(QByteArray(data))
    if not renderer.isValid():
        if name not in _warned:
            _warned.add(name)
            log.warning("WeldOS icon unparsable: %s", svg_path(name))
        return QPixmap()
    result = QPixmap(size, size)
    result.fill(Qt.transparent)
    from PySide6.QtGui import QPainter

    painter = QPainter(result)
    renderer.render(painter)
    painter.end()
    return result


def icon(name: str, size: int = 24, color: str | None = None) -> QIcon:
    """Return a QIcon for the bundled icon *name*.

    Rendered at 64 px internally (or *size* if larger) so it stays
    crisp when a button shows it bigger than *size*. With no colour
    given, the icon name's semantic colour is used. Returns a null
    QIcon if the icon file is missing — check with ``icon.isNull()``.
    """
    resolved = _resolve_color(name, color)
    key = (name, size, resolved)
    if key not in _cache:
        render_size = max(size, 64)
        pm = pixmap(name, render_size, resolved)
        result = QIcon(pm) if not pm.isNull() else QIcon()
        if not pm.isNull():
            disabled = pixmap(name, render_size, "#74808E")
            result.addPixmap(disabled, QIcon.Mode.Disabled)
            if resolved != ICON_ON_PRIMARY:
                selected = pixmap(name, render_size, "#D2E7FF")
                result.addPixmap(selected, QIcon.Mode.Normal, QIcon.State.On)
        _cache[key] = result
    return _cache[key]


def icon_for(label: str, size: int = 24, color: str | None = None) -> QIcon:
    """QIcon for a UI button label, via :data:`BUTTON_ICONS`.

    The label is matched with its icon glyph / trailing text stripped
    (e.g. ``"Import CAD"`` or ``"Workflow screens"``). With no colour
    given, the label's semantic colour from :data:`ICON_COLORS` is
    used — it wins over the icon name's colour, because the label
    knows what the button does. Unknown labels return a null QIcon —
    add the mapping to :data:`BUTTON_ICONS`.
    """
    clean = label.strip().split("\n")[-1].strip()
    name = BUTTON_ICONS.get(clean) or BUTTON_ICONS.get(label.strip())
    if name is None:
        return QIcon()
    resolved = color
    if resolved is None:
        resolved = ICON_COLORS.get(clean) or ICON_COLORS.get(label.strip())
    return icon(name, size=size, color=resolved)
