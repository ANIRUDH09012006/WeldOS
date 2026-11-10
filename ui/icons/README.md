# WeldOS icons — bundled Lucide set

## Source & licence

- **Set:** Lucide, version **1.71.0** (downloaded 2026-11-10 from the
  official repo `lucide-icons/lucide`, `icons/*.svg` on `main`).
- **Licence:** ISC (permissive, free for commercial use, modify and
  redistribute — keep the copyright/permission notice with the files).
  Full text, reproduced here so it travels with the icons:

  > ISC License — Copyright (c) 2026 Lucide Icons and Contributors.
  > Permission to use, copy, modify, and/or distribute this software
  > for any purpose with or without fee is hereby granted, provided
  > that the above copyright notice and this permission notice appear
  > in all copies.

  Note: a few Lucide icons derive from the older Feather set and carry
  Feather's MIT licence as well; the ISC notice above covers the set
  as distributed. No visible attribution in the UI is required.
- **One set only — do not mix sets.** Every icon in this folder is
  Lucide. If a new icon is needed, add the Lucide file of the same
  name here and extend `BUTTON_ICONS` in `ui/icons.py`.

## Why Lucide (researched 2026-11-10)

| Set | Licence | Icons | Format / offline | Verdict |
| --- | --- | --- | --- | --- |
| **Lucide** | **ISC** | ~2,100 (v1.71: 4,092 files incl. variants) in one outline style, 24 px grid, 2 px stroke | Plain SVG files on GitHub, bundle offline, no font | **Chosen** — single consistent style, actively maintained (daily commits), every WeldOS control has a match, trivial Qt loading |
| Material Symbols | Apache 2.0 | ~3,900 in 6 styles | SVG on GitHub / variable font; Apache asks for licence copy + marking changed files | Good, but variable-font-first and 6 styles invite inconsistency; heavier licence admin |
| Tabler | MIT | ~6,000 outline + filled | Plain SVG on GitHub | Largest set, but two styles (outline/filled) and a much bigger surface to stay consistent in |
| Phosphor | MIT | ~1,500 in 6 weights | Plain SVG on GitHub | 6 weights is overkill for one desktop app; one weight would be picked anyway |
| Feather | MIT | 287 | Plain SVG | Stale — no commit since Mar 2025; too few icons (no robot, flame, route, …) |
| Font Awesome Free | CC BY 4.0 (icons) + SIL OFL (fonts) + MIT (code) | ~2,000 free (Pro paywalled) | SVG/font; attribution embedded in files | Split licence + paywalled Pro icons; more licence friction than Lucide |

## Dark-theme recolouring

Lucide SVGs ship with `stroke="currentColor"`, which Qt's
`QSvgRenderer` renders as **black** — invisible on the dark panels
(#2D2D2D). Every file in this folder was recoloured at download time
to `stroke="#E8EAED"` (light grey). `ui/icons.py` (`icon()` /
`pixmap()`) renders through `QSvgRenderer`, replacing the baked-in
`#E8EAED` (and the one `fill`, `circle-dot`'s dot) with the
requested colour before rendering, and thickening the stroke from
2 to 2.5 px at render time. Do **not** reintroduce `currentColor`
files; if you re-download an icon, recolour it the same way.

## Colour palette (2026-11-10, user feedback: icons were dull and
blended into the dark background)

Every icon carries a semantic colour — one colour per meaning,
reused everywhere that meaning appears. The palette (all readable
on #2D2D2D / #1A1D21) lives in `ui/icons.py` as `ICON_BLUE` …
`ICON_GREY`, with `ICON_COLORS` (label → colour, wins in
`icon_for()`) and `ICON_NAME_COLORS` (icon name → colour, the
default in `icon()` / `pixmap()`):

| Colour | Hex | Meaning |
| --- | --- | --- |
| Blue | `#60A5FA` | File / open / import / export / primary path |
| Green | `#4ADE80` | Confirm / apply / verify / go / play / simulate |
| Orange | `#FB923C` | Pick / select (edges, faces, seams) and welding |
| Amber | `#FBBF24` | Measure / material / edit / reset / info |
| Purple | `#C084FC` | Robot and moving things (robot, move, jog, base) |
| Teal | `#2DD4BF` | Detect / search / scan, views and workflow |
| Pink | `#F472B6` | Location / target and learn / documentation |
| Red | `#F87171` | Clear / delete / close / record / collision |
| Grey | `#9AA0A6` | Plain navigation and settings (neutral) |

Icons on primary blue buttons (`#0E70C0`) render white
(`ICON_ON_PRIMARY`): a coloured icon on blue washes out (the
Browse folder was blue-on-blue). The white "New Project" plus on
its blue tile is the same rule. An explicit `color=` argument on
any `icon()` / `pixmap()` / `icon_for()` call still overrides the
mapped colour.

## Files

- `*.svg` (77 files) — the bundled icons, listed by `ui/icons.py::names()`.
- `weldos.png` (256 px) and `weldos.ico` (16/32/48/256 px) — the
  WeldOS app icon (blue #0E70C0 "W" on dark #2D2D2D), drawn locally
  with Pillow from DejaVu Sans Bold. **Not** a Lucide icon; generated,
  not hotlinked. Wired in `main.py` (`app.setWindowIcon`, item 6,
  2026-11-10) and on `MainWindow` itself.
- `ui/icons.py` (outside this folder) — `icon(name, size=24,
  color=None) -> QIcon`, `pixmap(name, size=24, color=None) ->
  QPixmap`, `icon_for(label, ...)` (label colour wins),
  `BUTTON_ICONS` + `ICON_COLORS` + `ICON_NAME_COLORS` mappings,
  `available(name)`, `names()`. No colour given → the mapped
  semantic colour. Missing file → null QIcon, never an exception.

## Button → icon mapping (mirrors `BUTTON_ICONS` in `ui/icons.py`)

Icon rail / workspace tabs: Home `house`, Projects `folder`,
Robot Library `bot`, Settings `settings`, CAD `box`,
Path Generation `route`, Simulation `play`, Robot `bot`.
(Geometry `shapes` and Optimization `gauge` were pruned
2026-11-10 with those tabs — feedback item 3.) Right tabs:
Properties `sliders-horizontal`, Welding `flame`.

CAD ribbon: Import CAD `folder-open`, Load Sample `puzzle`,
Auto Detect `scan-search`, Pick Edge `hexagon`,
Pick Face `square`, Trajectory `spline`,
Select All `square-check-big`, Clear `x`, Seam Type `layers`,
Verify `clipboard-check`, Move Model `move`, Measure `ruler`,
Material `package`. (Labels `tag`, Align
`align-center-horizontal`, Section `scissors` were pruned
2026-11-10 with those buttons — feedback item 2.)

Path Generation: Generate Path `route`, Sequence `list-ordered`,
Torch Angle `angle`, Lead In/Out `corner-up-right`,
Weave `waves-horizontal`. Simulation: Simulate `play`,
Reset `rotate-ccw`, Record `circle-dot`,
Collision Check `triangle-exclamation-point`, Reach Map `map-pin`,
Full Simulation `chart-column`. Robot: Select Robot `bot`,
Reposition Base `locate-fixed`, Place Base `crosshair`,
TCP `target`, Weld Parameters `flame`, Jog `joystick`, Deploy `rocket`.
(Optimisation `arrow-up-down` / `timer` and the Geometry-tab
placeholders were pruned with those tabs — feedback item 3.)

Chrome / other screens: Workflow screens `chevron-down`,
Search `search`, New Project `plus`, New project `folder-plus`,
Open Project `folder`, View all `chevron-right`, Learn `book-open`,
Grid `layout-grid`, List `list`, Use selected `check`,
Return home / Back `arrow-left`, Next `arrow-right`,
Browse `folder-open`, Up `arrow-up`, Down `arrow-down`,
Save `save`, Edit `pencil`, Export `download`,
Export job `file-text`, Preview points `mouse-pointer-click`,
Loop `repeat`, Info `info`, Close `x`, Flow `workflow`.

Timeline transport (icon-only): Start `skip-back`,
Previous `chevron-left`, Play `play`, Pause `pause`,
Next step `chevron-right`, End `skip-forward`.
Browser / viewport: Visible `eye`, Hidden `eye-off`.

Notes for the applying worker: (1) Geometry and Optimization tabs
were removed by feedback item 3 — their mappings were pruned from
`BUTTON_ICONS` with them. (2) Labels / Align / Section were removed
from the CAD ribbon by item 2; Face became the real Pick Face
feature there. (3) "● Simulator" in the top bar is a status dot, not an icon
button — leave it as text. (4) Keep the text label under/next to
each icon (icon + label, not icon-only) except the timeline
transport and other icon-only controls.
