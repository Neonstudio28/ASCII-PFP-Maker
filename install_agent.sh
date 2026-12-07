#!/bin/bash
# Install ASCII PFP Maker for humans and AI coding agents.
#
#   ./install_agent.sh                 # just the ascii-pfp command
#   ./install_agent.sh --claude        # + Claude Code skill
#   ./install_agent.sh --codex         # + Codex global instructions
#   ./install_agent.sh --opencode      # + OpenCode global instructions
#   ./install_agent.sh --all           # everything above
#   ./install_agent.sh --agents DIR    # + AGENTS.md block in DIR
#   ./install_agent.sh --uninstall     # remove what this script installed
#
# The command is installed to ~/.local/bin/ascii-pfp.
set -euo pipefail
cd "$(dirname "$0")"
REPO="$(pwd)"

BIN_DIR="$HOME/.local/bin"
LAUNCHER="$BIN_DIR/ascii-pfp"
CLAUDE_SKILL_DEST="$HOME/.claude/skills/ascii-pfp"

DO_CLAUDE=0
DO_CODEX=0
DO_OPENCODE=0
DO_UNINSTALL=0
EXTRA_AGENT_DIRS=()
PY=""

usage() {
    sed -n '2,12p' "$0" | sed 's/^# \{0,1\}//'
}

while [ $# -gt 0 ]; do
    case "$1" in
        --claude) DO_CLAUDE=1 ;;
        --codex) DO_CODEX=1 ;;
        --opencode) DO_OPENCODE=1 ;;
        --all) DO_CLAUDE=1; DO_CODEX=1; DO_OPENCODE=1 ;;
        --agents)
            [ $# -ge 2 ] || { echo "install_agent.sh: --agents needs a directory" >&2; exit 2; }
            EXTRA_AGENT_DIRS+=("$2")
            shift
            ;;
        --uninstall) DO_UNINSTALL=1 ;;
        -h|--help) usage; exit 0 ;;
        *) echo "install_agent.sh: unknown option: $1" >&2; usage; exit 2 ;;
    esac
    shift
done

say() { printf '  %s\n' "$*"; }

resolve_python() {
    local cand
    for cand in "$REPO/.venv/bin/python" "$REPO/.venv-build/bin/python" python3; do
        if command -v "$cand" >/dev/null 2>&1 && "$cand" -c "import PIL" >/dev/null 2>&1; then
            PY="$cand"
            return 0
        fi
    done
    echo "No Python with Pillow found - creating $REPO/.venv ..."
    python3 -m venv "$REPO/.venv"
    "$REPO/.venv/bin/python" -m pip install --upgrade pip -q
    "$REPO/.venv/bin/python" -m pip install -q pillow pillow-heif
    PY="$REPO/.venv/bin/python"
}

install_cli() {
    resolve_python
    mkdir -p "$BIN_DIR"
    cat > "$LAUNCHER" <<EOF
#!/bin/sh
# ascii-pfp - ASCII PFP Maker CLI (installed by install_agent.sh)
exec "$PY" "$REPO/ascii_pfp.py" "\$@"
EOF
    chmod +x "$LAUNCHER"
    say "command:  $LAUNCHER"
    case ":$PATH:" in
        *":$BIN_DIR:"*) ;;
        *) say "note: $BIN_DIR is not on PATH - add it to use 'ascii-pfp' directly" ;;
    esac
}

uninstall_cli() {
    if [ -e "$LAUNCHER" ]; then
        rm -f "$LAUNCHER"
        say "removed:  $LAUNCHER"
    fi
}

install_claude() {
    mkdir -p "$HOME/.claude/skills"
    ln -sfn "$REPO/.claude/skills/ascii-pfp" "$CLAUDE_SKILL_DEST"
    say "claude:   $CLAUDE_SKILL_DEST -> $REPO/.claude/skills/ascii-pfp"
}

uninstall_claude() {
    if [ -L "$CLAUDE_SKILL_DEST" ]; then
        rm -f "$CLAUDE_SKILL_DEST"
        say "removed:  $CLAUDE_SKILL_DEST"
    elif [ -d "$CLAUDE_SKILL_DEST" ]; then
        rm -rf "$CLAUDE_SKILL_DEST"
        say "removed:  $CLAUDE_SKILL_DEST"
    fi
}

write_agents_block() {
    local file="$1"
    mkdir -p "$(dirname "$file")"
    "$PY" - "$file" "$REPO" <<'PY'
import sys
from pathlib import Path

path = Path(sys.argv[1])
repo = sys.argv[2]
start = "<!-- ascii-pfp:start -->"
end = "<!-- ascii-pfp:end -->"
block = f"""{start}
## ASCII PFP Maker
`ascii-pfp` turns a photo into dense ASCII art profile pictures:

    ascii-pfp IMAGE -w 50 --png pfp.png

Use it whenever a task involves ASCII art, ASCII avatars or PFPs.
Project: {repo} - read its AGENTS.md before changing code.
{end}"""
text = path.read_text(encoding="utf-8") if path.exists() else ""
if start in text and end in text:
    text = text[: text.index(start)] + block + text[text.index(end) + len(end):]
else:
    text = (text.rstrip() + "\n\n" if text.strip() else "") + block + "\n"
path.write_text(text, encoding="utf-8")
PY
    say "agent:    $file"
}

remove_agents_block() {
    local file="$1"
    [ -f "$file" ] || return 0
    "$PY" - "$file" <<'PY'
import sys
from pathlib import Path

path = Path(sys.argv[1])
start = "<!-- ascii-pfp:start -->"
end = "<!-- ascii-pfp:end -->"
text = path.read_text(encoding="utf-8")
if start in text and end in text:
    text = text[: text.index(start)] + text[text.index(end) + len(end):]
    path.write_text(text.strip("\n") + "\n" if text.strip() else "", encoding="utf-8")
PY
    say "cleaned:  $file"
}

if [ "$DO_UNINSTALL" -eq 1 ]; then
    resolve_python
    echo "Uninstalling ASCII PFP Maker agent integration..."
    uninstall_cli
    uninstall_claude
    remove_agents_block "$HOME/.codex/AGENTS.md"
    remove_agents_block "$HOME/.config/opencode/AGENTS.md"
    for dir in ${EXTRA_AGENT_DIRS[@]+"${EXTRA_AGENT_DIRS[@]}"}; do
        remove_agents_block "$dir/AGENTS.md"
    done
    echo "Done. The project itself was not touched."
    exit 0
fi

echo "Installing ASCII PFP Maker agent integration..."
install_cli
[ "$DO_CLAUDE" -eq 1 ] && install_claude
[ "$DO_CODEX" -eq 1 ] && write_agents_block "$HOME/.codex/AGENTS.md"
[ "$DO_OPENCODE" -eq 1 ] && write_agents_block "$HOME/.config/opencode/AGENTS.md"
for dir in ${EXTRA_AGENT_DIRS[@]+"${EXTRA_AGENT_DIRS[@]}"}; do
    write_agents_block "$dir/AGENTS.md"
done

echo
echo "Try it:  ascii-pfp tests/v4_visual/portrait.png -w 40"
echo "Undo:    ./install_agent.sh --uninstall"
