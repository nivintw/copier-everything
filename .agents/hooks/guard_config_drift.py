# SPDX-FileCopyrightText: © 2026 Tyler Nivin
# SPDX-License-Identifier: MIT

# /// script
# requires-python = ">=3.14"
# ///
"""PreToolUse guard: warn on twin drift between repo root and `template/`.

Self-contained, multi-harness PEP 723 script (Claude Code + Antigravity), invoked via
``uv run --quiet --script``. Auto-detects the caller's stdin payload shape (Antigravity
``toolCall`` vs. Claude Code ``tool_name``) and anchors path resolution to the edited file's
nearest ``.git`` root so it stays worktree-safe regardless of session ``cwd``.

copier-everything keeps certain files as both a templated source under ``template/`` and a
rendered copy at the repo root — "twins" that should stay in sync (``scripts/resync_twins.py``
copies the byte-identical twins over root). This hook warns at edit time when you touch one side,
naming its partner.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

# Tools that write to a file — the only ones this guard acts on.
_CLAUDE_WRITE_TOOLS = frozenset({"Edit", "Write", "MultiEdit"})
_ANTIGRAVITY_WRITE_TOOLS = frozenset({"edit_file", "write_file"})

# Files kept in sync between the repo root and their `template/` source (advisory edit-time
# twin-drift reminder).
WATCHED: frozenset[str] = frozenset(
    {
        "rumdl.toml",
        ".yamllint.yaml",
        "lychee.toml",
        ".github/workflows/approve-bot-prs.yml",
        ".github/workflows/dependabot-auto-merge.yml",
        ".github/workflows/renovate.yml",
        ".github/actionlint.yaml",
        "scripts/check-binary-pins.sh",
        ".github/workflows/label-hygiene.yml",
        ".github/workflows/pr.yml",
        ".github/workflows/link-check.yml",
        ".github/workflows/docs.yml",
        "LICENSE",
        "LICENSES/MIT.txt",
        "docs/astro.config.mjs",
        "docs/bunfig.toml",
        "docs/package.json",
        "docs/tsconfig.json",
        "docs/public/favicon.svg",
        "docs/src/assets/logo.svg",
        "docs/src/content.config.ts",
        "docs/src/content/docs/404.md",
        "docs/src/styles/custom.css",
        "mise.toml",
        "pyproject.toml",
        ".cz.toml",
        ".vscode/settings.json",
        ".vscode/extensions.json",
        ".editorconfig",
        "scripts/refresh-binary-checksums.sh",
    }
)


def detect_harness(event: dict[str, object]) -> str:
    """Return ``'antigravity'`` when the payload carries ``toolCall``, else ``'claude'``."""
    return "antigravity" if "toolCall" in event else "claude"


def _as_dict(value: object) -> dict[str, object]:
    return value if isinstance(value, dict) else {}


def _edited_path(event: dict[str, object], harness: str) -> str | None:
    """Return the target file path for a write/edit tool call, else None."""
    if harness == "antigravity":
        tool_call = _as_dict(event.get("toolCall"))
        if tool_call.get("name") not in _ANTIGRAVITY_WRITE_TOOLS:
            return None
        path = _as_dict(tool_call.get("args")).get("Path")
        return path if isinstance(path, str) and path else None
    if event.get("tool_name") not in _CLAUDE_WRITE_TOOLS:
        return None
    path = _as_dict(event.get("tool_input")).get("file_path")
    return path if isinstance(path, str) and path else None


def _resolve_target(event: dict[str, object], raw_path: str) -> Path:
    """Resolve `raw_path`, anchoring relative paths against `event['cwd']` when provided."""
    candidate = Path(raw_path)
    if not candidate.is_absolute():
        cwd = event.get("cwd")
        if isinstance(cwd, str) and cwd:
            candidate = Path(cwd) / candidate
    return candidate.resolve()


def _project_root(start: Path) -> Path | None:
    """Walk upward from `start` (inclusive) to the nearest directory holding `.git`."""
    for directory in (start, *start.parents):
        if (directory / ".git").exists():
            return directory
    return None


def _twin_partner(relative: Path, root: Path) -> str | None:
    """Return the twin partner for `relative` (from `root`), or None if not a twin here.

    Fires only when a ``template/`` dir exists (the dogfood repo). Editing a root twin points at
    its ``template/`` source; editing under ``template/`` points back at the root copy.
    """
    if not (root / "template").is_dir():
        return None
    parts = relative.parts
    if parts and parts[0] == "template":
        # template/<...>/name.jinja -> strip leading `template/`, `.jinja` suffix, and any
        # `{% if ... %}segment{% endif %}` conditional-path wrappers to get the root twin path.
        inner = Path(*parts[1:])
        stem = inner.with_suffix("") if inner.suffix == ".jinja" else inner
        root_rel = "/".join(re.sub(r"\{%.*?%\}", "", segment) or segment for segment in stem.parts)
        return root_rel if root_rel in WATCHED and (root / root_rel).exists() else None
    posix = relative.as_posix()
    return f"template/{posix}(.jinja) source" if posix in WATCHED else None


def decide(event: dict[str, object]) -> tuple[str, str]:
    """Evaluate a PreToolUse event and return ``(action, message)`` (allow|warn_allow)."""
    harness = detect_harness(event)
    raw_path = _edited_path(event, harness)
    if not raw_path:
        return "allow", ""
    file = _resolve_target(event, raw_path)
    root = _project_root(file.parent)
    if root is None:
        return "allow", ""
    try:
        relative = file.relative_to(root)
    except ValueError:
        return "allow", ""

    partner = _twin_partner(relative, root)
    if partner is not None:
        return "warn_allow", (
            f"guard_config_drift: {relative} is a dogfood twin — keep its partner ({partner}) in "
            f"sync, or run `uv run python scripts/resync_twins.py` after this edit. "
            "(Allowing the edit.)"
        )
    return "allow", ""


def emit(harness: str, action: str, message: str) -> None:
    """Write the harness-appropriate PreToolUse JSON response to stdout (and stderr on warn)."""
    if harness == "antigravity":
        if action == "warn_allow":
            sys.stderr.write(f"{message}\n")
            payload: dict[str, object] = {"decision": "allow", "reason": message}
        else:
            payload = {"decision": "allow"}
        sys.stdout.write(json.dumps(payload) + "\n")
        return

    if action == "warn_allow":
        sys.stderr.write(f"{message}\n")
        sys.stdout.write(json.dumps({"systemMessage": message}) + "\n")


def main() -> None:
    """Read a PreToolUse JSON event from stdin and emit the guard decision."""
    raw = sys.stdin.read().strip()
    if not raw:
        return
    try:
        event = json.loads(raw)
    except json.JSONDecodeError:
        return
    if not isinstance(event, dict):
        return
    harness = detect_harness(event)
    action, message = decide(event)
    emit(harness, action, message)


if __name__ == "__main__":
    main()
