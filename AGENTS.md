# ASCII PFP Maker

Cross-agent instructions for this repository. `AGENTS.md` is the shared
convention read by Codex, OpenCode, Cursor, Claude Code (via `CLAUDE.md`) and
other agents.

ASCII PFP Maker turns photos into dense ASCII art profile pictures. It is a
macOS desktop app ("ASCII Studio") plus a headless CLI. Pure Python + Pillow,
no network access, no services.

## Layout

- `img2ascii.py` - ASCII conversion engine and text CLI
- `ascii_render.py` - pure-Pillow rendering (character grid to bitmap, PNG/HTML export)
- `ascii_gui.py` - Tkinter desktop app "ASCII Studio"
- `ascii_pfp.py` - headless PFP CLI, installed as the `ascii-pfp` command
- `tests/` - regression suites and visual fixtures
- `build_app.sh`, `install_app.sh`, `ASCII Studio.spec`, `make_icon.py` - macOS app packaging
- `install_agent.sh` - installs the CLI and wires it into AI agents

## Run

```sh
# desktop app
python3 ascii_gui.py [IMAGE]

# PFP CLI (reference look by default: 50 cols, black bg, filled cells)
python3 ascii_pfp.py IMAGE
python3 ascii_pfp.py IMAGE -w 60 --png pfp.png

# engine only (80 cols, white bg)
python3 img2ascii.py IMAGE -w 80
```

## Test

```sh
python3 tests/run_checks.py        # CLI regression suite
```

## Rules for agents

- Keep the reference look as the PFP default: width 50, aspect 0.6, black
  background, a glyph in every cell, 10% glyph lift.
- Do not rename public files or CLI flags; tests and scripts depend on them.
- Do not commit build artifacts: `.venv*`, `build/`, `dist/`, generated `assets/`.
- This project targets macOS (Menlo is the art font). Linux falls back to
  DejaVu Sans Mono.
- After packaging changes, install and open the app before claiming success.
