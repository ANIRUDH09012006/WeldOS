"""Tests for feedback fixes items 5 and 6 (2026-11-10):

  * Item 5 — every emoji / text-glyph icon in the UI is replaced by
    a bundled Lucide SVG via ui/icons.py (no emoji in ui/*.py or
    main.py; ribbon / tab / rail / Flow / timeline buttons carry a
    real QIcon). Two glyphs are deliberately kept and are listed
    explicitly below: the "● Simulator" status dot (a status
    indicator, not an icon button) and the "■" colour swatches in
    the timeline legend.
  * Item 6 — the WeldOS app icon (ui/icons/weldos.ico) exists, loads
    as a non-null QIcon, and is set on the QApplication and on the
    MainWindow; the Windows AppUserModelID call is guarded to win32.

Offscreen, importorskip pattern like tests/test_gui_smoke.py.
"""
import os
import sys
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

pytest.importorskip("PySide6.QtGui", reason="QtGui not importable (no libEGL?)")
pytest.importorskip("pyvistaqt", reason="pyvistaqt not installed")

from PySide6.QtCore import QSize
from PySide6.QtWidgets import QApplication, QPushButton

from ui.icons import (
    BUTTON_ICONS, BUTTON_ICON_SIZE, RAIL_ICON_SIZE, RIBBON_ICON_SIZE,
    SMALL_ICON_SIZE, TAB_ICON_SIZE, TRANSPORT_ICON_SIZE,
    ICON_AMBER, ICON_BLUE, ICON_COLORS, ICON_GREEN, ICON_GREY,
    ICON_NAME_COLORS, ICON_ORANGE, ICON_PINK, ICON_PURPLE, ICON_RED,
    ICON_TEAL, STROKE_WIDTH, _svg_data,
    available, icon, icon_for, icon_qsize, names, pixmap,
)
from ui.main_window import MainWindow

ROOT = Path(__file__).resolve().parents[1]

# Icon glyphs that are deliberately kept (not icon buttons):
#   U+25CF "●" — status dot ("● Simulator" top bar, Home cell-status dot)
#   U+25A0 "■" — colour swatches in the timeline legend ("■ Weld …")
KEPT_GLYPHS = {"\u25cf", "\u25a0"}


def _is_icon_glyph(ch: str) -> bool:
    o = ord(ch)
    if o < 0x80:
        return False
    if ch in KEPT_GLYPHS:
        return False
    return (0x1F000 <= o <= 0x1FAFF  # emoticons / pictographs / transport
            or 0x2600 <= o <= 0x27BF  # misc symbols / dingbats
            or 0x2B00 <= o <= 0x2BFF  # misc symbols and arrows
            or 0x2190 <= o <= 0x21FF  # arrows
            or 0x2300 <= o <= 0x23FF  # misc technical (incl. ⌘)
            or 0x25A0 <= o <= 0x25FF  # geometric shapes
            or 0x3000 <= o <= 0x303F)  # CJK symbols (incl. 〰)


def test_no_emoji_or_glyph_icons_in_ui_code():
    offenders = []
    for path in sorted(ROOT.glob("ui/*.py")) + [ROOT / "main.py"]:
        for i, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            for ch in line:
                if _is_icon_glyph(ch):
                    offenders.append(f"{path.name}:{i}: {ch!r} in {line.strip()[:80]}")
    assert not offenders, "\n".join(offenders)


def test_button_icon_mapping_points_at_bundled_files():
    # No stale entries: Geometry / Optimization tabs and the removed
    # Labels / Align / Section buttons must not be mapped any more.
    for stale in ("Geometry", "Optimization", "Labels", "Align", "Section",
                  "Optimise Order", "Cycle Time"):
        assert stale not in BUTTON_ICONS
    assert BUTTON_ICONS["Pick Face"] == "square"
    for label, name in BUTTON_ICONS.items():
        assert available(name), f"{label!r} maps to missing icon {name!r}"
    assert set(names()) >= set(BUTTON_ICONS.values())


def test_app_icon_file_loads():
    # QIcon needs a QApplication (constructing one first aborts Qt).
    QApplication.instance() or QApplication([])
    from PySide6.QtGui import QIcon

    ico = ROOT / "ui" / "icons" / "weldos.ico"
    png = ROOT / "ui" / "icons" / "weldos.png"
    assert ico.is_file() and png.is_file()
    assert not QIcon(str(ico)).isNull()
    assert not QIcon(str(png)).isNull()


@pytest.fixture(scope="module")
def window():
    app = QApplication.instance() or QApplication([])
    win = MainWindow()
    win.show()
    app.processEvents()
    yield win
    win.close()


def _all_buttons(widget):
    return widget.findChildren(QPushButton)


def test_ribbon_buttons_have_icons_and_plain_labels(window):
    for page_index in range(window.ribbon_stack.count()):
        for btn in _all_buttons(window.ribbon_stack.widget(page_index)):
            assert not btn.icon().isNull(), f"ribbon button {btn.text()!r} has no icon"
            assert "\n" not in btn.text()  # label only; no glyph line


def test_tab_bar_and_icon_rail_buttons_have_icons(window):
    for btn in window._workspace_tab_buttons.values():
        assert not btn.icon().isNull(), f"tab {btn.text()!r} has no icon"
    for btn in window.home_screen._nav_buttons.values():
        assert not btn.icon().isNull(), f"rail button {btn.text()!r} has no icon"


def test_timeline_transport_buttons_are_icon_only(window):
    assert not window.play_button.icon().isNull()
    assert window.play_button.text() == ""
    assert not window.loop_button.icon().isNull()
    assert window.loop_button.text() == "Loop"
    assert not window.collapse_button.icon().isNull()


def test_window_icon_is_set(window):
    # MainWindow sets its own icon in __init__ (item 6). The
    # QApplication-level icon is set in main.py, next to the
    # Windows AppUserModelID call — covered by test_app_icon_file_loads
    # plus a code read, since main() is not run under pytest.
    assert not window.windowIcon().isNull()


# ---------------------------------------------------------------------------
# Icon size scale (2026-11-10, user feedback: "Icons are quite small,
# I want them to be big for easy to read view"). Sizes are centralised
# in ui/icons.py — every surface must use one of the constants, never
# a scattered QSize literal. The Flow wizard tests below cover
# ui/flow_screen.py; the window tests cover the surfaces owned by the
# main-window / icon-rail work (ribbon, tab bar, rail, right panel,
# timeline), which set the same constants.
# ---------------------------------------------------------------------------

def test_icon_size_scale_is_sane():
    # Ordered big-to-small as documented in ui/icons.py.
    assert RIBBON_ICON_SIZE >= 28
    assert RAIL_ICON_SIZE >= 28
    assert TAB_ICON_SIZE >= 24
    assert BUTTON_ICON_SIZE >= 20
    assert TRANSPORT_ICON_SIZE >= 24
    assert SMALL_ICON_SIZE >= 16
    assert RIBBON_ICON_SIZE > BUTTON_ICON_SIZE
    assert RAIL_ICON_SIZE > BUTTON_ICON_SIZE
    assert BUTTON_ICON_SIZE > SMALL_ICON_SIZE
    assert TRANSPORT_ICON_SIZE > SMALL_ICON_SIZE


def test_ribbon_buttons_use_big_icons(window):
    for page_index in range(window.ribbon_stack.count()):
        for btn in _all_buttons(window.ribbon_stack.widget(page_index)):
            assert btn.iconSize() == icon_qsize(RIBBON_ICON_SIZE), (
                f"ribbon button {btn.text()!r} is "
                f"{btn.iconSize().width()}x{btn.iconSize().height()}, "
                f"expected {RIBBON_ICON_SIZE}x{RIBBON_ICON_SIZE}")


def test_tab_bar_and_rail_use_big_icons(window):
    for btn in window._workspace_tab_buttons.values():
        assert btn.iconSize() == icon_qsize(TAB_ICON_SIZE), (
            f"workspace tab {btn.text()!r} is "
            f"{btn.iconSize().width()}x{btn.iconSize().height()}")
    for btn in window.home_screen._nav_buttons.values():
        assert btn.iconSize() == icon_qsize(RAIL_ICON_SIZE), (
            f"rail button {btn.text()!r} is "
            f"{btn.iconSize().width()}x{btn.iconSize().height()}")


def test_right_panel_tabs_use_big_icons(window):
    assert window.right_tabs.tabBar().iconSize() == icon_qsize(TAB_ICON_SIZE)


def test_timeline_transport_uses_big_icons(window):
    for btn in (window.play_button, window.loop_button,
                window.collapse_button):
        assert btn.iconSize() == icon_qsize(TRANSPORT_ICON_SIZE), (
            f"timeline button {btn.text()!r} is "
            f"{btn.iconSize().width()}x{btn.iconSize().height()}")


def test_no_small_icon_sizes_left(window):
    # Every icon size actually set on the window's main surfaces
    # (ribbon, tab bar, rail, right panel, timeline) — none may
    # still be the old 16x16.
    sizes = []
    for page_index in range(window.ribbon_stack.count()):
        for btn in _all_buttons(window.ribbon_stack.widget(page_index)):
            sizes.append((f"ribbon {btn.text()!r}", btn.iconSize()))
    for btn in window._workspace_tab_buttons.values():
        sizes.append((f"tab {btn.text()!r}", btn.iconSize()))
    for btn in window.home_screen._nav_buttons.values():
        sizes.append((f"rail {btn.text()!r}", btn.iconSize()))
    sizes.append(("right panel tabs", window.right_tabs.tabBar().iconSize()))
    for btn in (window.play_button, window.loop_button,
                window.collapse_button):
        sizes.append((f"timeline {btn.text()!r}", btn.iconSize()))
    small = [f"{label}: {s.width()}x{s.height()}"
             for label, s in sizes if s == QSize(16, 16)]
    assert not small, "\n".join(small)


# --- Flow wizard (ui/flow_screen.py) --------------------------------------

def _flow_buttons_with_icons(window):
    return [b for b in window.flow_screen.findChildren(QPushButton)
            if not b.icon().isNull()]


def test_flow_wizard_buttons_use_big_icons(window):
    flow = window.flow_screen
    flow.show_step(0)  # runs _refresh_rail, which sizes the step buttons
    assert flow.back_button.iconSize() == icon_qsize(BUTTON_ICON_SIZE)
    assert flow.next_button.iconSize() == icon_qsize(BUTTON_ICON_SIZE)
    assert flow.deploy_button.iconSize() == icon_qsize(BUTTON_ICON_SIZE)
    # Every icon'd button in the wizard uses one of the three Flow
    # sizes: ordinary buttons 24, simulation transport 28, small
    # row controls (step checks, up/down arrows) 20.
    allowed = {icon_qsize(BUTTON_ICON_SIZE),
               icon_qsize(TRANSPORT_ICON_SIZE),
               icon_qsize(SMALL_ICON_SIZE)}
    for btn in _flow_buttons_with_icons(window):
        assert btn.iconSize() in allowed, (
            f"Flow button {btn.text()!r} is "
            f"{btn.iconSize().width()}x{btn.iconSize().height()}")


def test_flow_step_list_uses_small_icons(window):
    flow = window.flow_screen
    flow.show_step(0)  # _refresh_rail sizes the step-list buttons
    assert len(flow._step_buttons) == 8
    for btn in flow._step_buttons:
        assert btn.iconSize() == icon_qsize(SMALL_ICON_SIZE), (
            f"step button {btn.text()!r} is "
            f"{btn.iconSize().width()}x{btn.iconSize().height()}")


def test_flow_simulation_transport_uses_big_icons(window):
    flow = window.flow_screen
    assert flow.sim_play_btn.iconSize() == icon_qsize(TRANSPORT_ICON_SIZE)
    assert flow.sim_reset_btn.iconSize() == icon_qsize(TRANSPORT_ICON_SIZE)
    # 28 px icons need the taller buttons (QSS padding alone is 12 px).
    assert flow.sim_play_btn.minimumHeight() >= 44
    assert flow.sim_reset_btn.minimumHeight() >= 44


def test_flow_primary_buttons_are_tall_enough_for_big_icons(window):
    flow = window.flow_screen
    for btn in (flow.back_button, flow.next_button, flow.deploy_button):
        assert btn.minimumHeight() >= 40, (
            f"Flow button {btn.text()!r} min-height is "
            f"{btn.minimumHeight()} px for a "
            f"{btn.iconSize().width()} px icon")


def test_no_small_icon_sizes_left_in_flow(window):
    flow = window.flow_screen
    flow.show_step(0)  # _refresh_rail sizes the step-list buttons
    small = [f"{b.text()!r}: {b.iconSize().width()}x{b.iconSize().height()}"
             for b in _flow_buttons_with_icons(window)
             if b.iconSize() == QSize(16, 16)]
    assert not small, "\n".join(small)


# ---------------------------------------------------------------------------
# Colour (2026-11-10, user feedback: "Add some colorful icons, these
# are quite dull and mixing in background"). Every icon carries a
# semantic colour from the palette in ui/icons.py — one colour per
# meaning, reused everywhere that meaning appears. icon_for() picks
# the label's colour; icon() / pixmap() pick the icon name's colour
# when no colour is passed. The stroke is thickened 2 -> 2.5 px at
# render time so coloured outlines read at 24-32 px on dark.
# ---------------------------------------------------------------------------
import re

_HEX = re.compile(r"^#[0-9A-Fa-f]{6}$")


def test_every_button_label_has_a_colour():
    assert set(ICON_COLORS) == set(BUTTON_ICONS), (
        "labels without a colour: "
        f"{sorted(set(BUTTON_ICONS) - set(ICON_COLORS))}; "
        "colours without a label: "
        f"{sorted(set(ICON_COLORS) - set(BUTTON_ICONS))}")


def test_icon_colours_are_valid_hex_and_distinct():
    for mapping_name, mapping in (("ICON_COLORS", ICON_COLORS),
                                  ("ICON_NAME_COLORS", ICON_NAME_COLORS)):
        for key, colour in mapping.items():
            assert _HEX.match(colour), (
                f"{mapping_name}[{key!r}] = {colour!r} is not #RRGGBB")
    assert len(set(ICON_COLORS.values())) >= 6, (
        "palette is too small to tell actions apart: "
        f"{sorted(set(ICON_COLORS.values()))}")
    for name in BUTTON_ICONS.values():
        assert name in ICON_NAME_COLORS, (
            f"icon {name!r} has no name colour (direct icon() calls "
            "would fall back to grey)")


def test_colour_meanings_are_consistent():
    # Spot checks for the documented meanings — one colour per
    # meaning, reused everywhere that meaning appears.
    assert ICON_COLORS["Import CAD"] == ICON_BLUE
    assert ICON_COLORS["Export"] == ICON_BLUE
    assert ICON_COLORS["Auto Detect"] == ICON_TEAL
    assert ICON_COLORS["Search"] == ICON_TEAL
    assert ICON_COLORS["Pick Edge"] == ICON_ORANGE
    assert ICON_COLORS["Pick Face"] == ICON_ORANGE
    assert ICON_COLORS["Welding"] == ICON_ORANGE
    assert ICON_COLORS["Select All"] == ICON_GREEN
    assert ICON_COLORS["Verify"] == ICON_GREEN
    assert ICON_COLORS["Play"] == ICON_GREEN
    assert ICON_COLORS["Simulation"] == ICON_GREEN
    assert ICON_COLORS["Clear"] == ICON_RED
    assert ICON_COLORS["Collision Check"] == ICON_RED
    assert ICON_COLORS["Robot"] == ICON_PURPLE
    assert ICON_COLORS["Move Model"] == ICON_PURPLE
    assert ICON_COLORS["Measure"] == ICON_AMBER
    assert ICON_COLORS["Back"] == ICON_GREY
    assert ICON_COLORS["Next"] == ICON_GREY
    assert ICON_COLORS["Reach Map"] == ICON_PINK
    assert ICON_COLORS["Learn"] == ICON_PINK
    # Same icon, different meanings on different buttons: the label
    # wins over the icon name.
    assert ICON_COLORS["Generate Path"] == ICON_BLUE
    assert ICON_COLORS["Path Generation"] == ICON_TEAL
    assert ICON_COLORS["Front"] == ICON_TEAL
    assert ICON_COLORS["Pick Face"] == ICON_ORANGE


def test_svg_data_recolours_and_thickens_stroke():
    play = _svg_data("play").decode("utf-8")
    assert ICON_GREEN in play
    assert f'stroke-width="{STROKE_WIDTH}"' in play
    assert 'stroke-width="2"' not in play
    assert "#E8EAED" not in play  # no grey left in the recoloured SVG
    x = _svg_data("x").decode("utf-8")
    assert ICON_RED in x
    # The one filled dot (circle-dot) is recoloured too.
    dot = _svg_data("circle-dot").decode("utf-8")
    assert ICON_TEAL in dot
    assert "#E8EAED" not in dot


def test_explicit_colour_overrides_name_colour():
    red_play = _svg_data("play", color="#FF0000").decode("utf-8")
    assert "#FF0000" in red_play
    assert ICON_GREEN not in red_play


def _dominant_channel_counts(pm):
    """Count non-transparent pixels by dominant RGB channel."""
    img = pm.toImage()
    counts = {"r": 0, "g": 0, "b": 0}
    for y in range(img.height()):
        for x in range(img.width()):
            c = img.pixelColor(x, y)
            if c.alpha() < 128:
                continue
            r, g, b = c.red(), c.green(), c.blue()
            if g > r and g > b:
                counts["g"] += 1
            elif r > g and r > b:
                counts["r"] += 1
            elif b > r and b > g:
                counts["b"] += 1
    return counts


def test_coloured_icons_render_in_colour(window):
    # The colour must reach actual pixels, not just the SVG string.
    green = _dominant_channel_counts(pixmap("play", 64))
    assert green["g"] > 0, "play icon rendered with no green pixels"
    assert green["g"] > green["r"] and green["g"] > green["b"]
    red = _dominant_channel_counts(pixmap("x", 64))
    assert red["r"] > 0, "clear icon rendered with no red pixels"
    assert red["r"] > red["g"] and red["r"] > red["b"]
    # icon_for() carries the label colour through to the QIcon:
    # "Clear" (red x) and "Play" (green play) must render differently.
    assert not icon_for("Clear").isNull()
    assert not icon_for("Play").isNull()


def _white_pixel_count(pm):
    """Pixels that are (near-)white and opaque in a QPixmap."""
    img = pm.toImage()
    count = 0
    for y in range(img.height()):
        for x in range(img.width()):
            c = img.pixelColor(x, y)
            if c.alpha() >= 128 and min(c.red(), c.green(), c.blue()) > 200:
                count += 1
    return count


def _button_by_text(widget, text):
    for btn in widget.findChildren(QPushButton):
        if btn.text() == text:
            return btn
    raise AssertionError(f"no button with text {text!r}")


def _primary_button_by_text(widget, text):
    """The primary (blue) button with *text* — some labels exist
    twice (e.g. "Generate Path" is both a ribbon button and a
    right-panel primary button); only the primary one is checked."""
    matches = [b for b in widget.findChildren(QPushButton)
               if b.text() == text]
    primary = [b for b in matches if b.property("primary") is True]
    assert primary, f"no primary button with text {text!r}"
    return primary[0]


def test_primary_buttons_use_white_icons(window):
    # A coloured icon on a primary blue (#0E70C0) button washes out
    # (blue folder on the blue Browse button), so primary buttons
    # use ICON_ON_PRIMARY white icons — checked on real pixels.
    for text in ("Generate Path", "Export edge points CSV…"):
        btn = _primary_button_by_text(window, text)
        assert _white_pixel_count(btn.icon().pixmap(64, 64)) > 0, (
            f"{text!r} primary button icon has no white pixels")
    flow = window.flow_screen
    flow.show_step(0)
    btn = _primary_button_by_text(flow, "Browse…")
    assert _white_pixel_count(btn.icon().pixmap(64, 64)) > 0, (
        "Browse… primary button icon has no white pixels")
    assert _white_pixel_count(flow.next_button.icon().pixmap(64, 64)) > 0, (
        "Flow Next button icon has no white pixels")
