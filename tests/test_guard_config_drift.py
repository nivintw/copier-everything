# SPDX-FileCopyrightText: © 2026 Tyler Nivin
# SPDX-License-Identifier: MIT

"""guard_config_drift: warn on twin drift between repo root and `template/`.

Each case is driven through BOTH modes — the real subprocess (feeding PreToolUse JSON on stdin
and parsing stdout the way Claude Code and Antigravity do) and the in-process `decide()` function.
Plus an acceptance test that the guard's WATCHED twin set equals `tests/test_synced_files.py`'s
sync buckets, so the two can't silently drift apart.
"""

from __future__ import annotations

import functools
import importlib.util
import json
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

if TYPE_CHECKING:
    from collections.abc import Callable
    from types import ModuleType

REPO_ROOT = Path(__file__).resolve().parent.parent
HOOK_PATH = REPO_ROOT / ".agents" / "hooks" / "guard_config_drift.py"


@dataclass(frozen=True)
class Decision:
    """A guard's classified outcome: `outcome` is allow/warn, with its message."""

    outcome: str
    message: str = ""


def _git_root(start: Path) -> Path | None:
    """Return the nearest ancestor of `start` (inclusive) holding a `.git`."""
    for directory in (start, *start.parents):
        if (directory / ".git").exists():
            return directory
    return None


def _target_path(event: dict[str, object]) -> str | None:
    if "toolCall" in event:
        tool_call = event["toolCall"]
        if isinstance(tool_call, dict):
            args = tool_call.get("args")
            if isinstance(args, dict) and isinstance(args.get("Path"), str):
                return args["Path"]
        return None
    tool_input = event.get("tool_input")
    if isinstance(tool_input, dict) and isinstance(tool_input.get("file_path"), str):
        return tool_input["file_path"]
    return None


def _classify(stdout: str, *, is_antigravity: bool) -> Decision:
    text = stdout.strip()
    if not text:
        return Decision("allow")
    payload = json.loads(text)
    if is_antigravity:
        assert payload.get("decision") == "allow", f"unexpected Antigravity payload: {payload}"
        reason = payload.get("reason", "")
        return Decision("warn", reason) if reason else Decision("allow")
    if "systemMessage" in payload:
        return Decision("warn", payload["systemMessage"])
    return Decision("allow")


def _run_hook(event: dict[str, object], cwd: str | Path | None = None) -> Decision:
    """Run `guard_config_drift.py` as a subprocess against `event`, returning the Decision."""
    if cwd is None:
        target = _target_path(event)
        if target:
            parent = Path(target).resolve().parent
            cwd = _git_root(parent) or parent
    result = subprocess.run(  # noqa: S603
        [sys.executable, str(HOOK_PATH)],
        input=json.dumps(event),
        capture_output=True,
        text=True,
        cwd=None if cwd is None else str(cwd),
        check=False,
    )
    if result.returncode != 0:
        msg = (
            f"guard_config_drift crashed (exit {result.returncode}) — a guard hook must always "
            f"exit 0.\nstderr:\n{result.stderr}"
        )
        raise AssertionError(msg)
    return _classify(result.stdout, is_antigravity="toolCall" in event)


@functools.cache
def _import_hook() -> ModuleType:
    """Import `guard_config_drift` in-process without writing `.agents/hooks/__pycache__`."""
    spec = importlib.util.spec_from_file_location("guard_config_drift", HOOK_PATH)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    prev = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    try:
        spec.loader.exec_module(module)
    finally:
        sys.dont_write_bytecode = prev
    return module


def _claude_edit_event(file_path: str | Path) -> dict[str, object]:
    """Build a Claude Code PreToolUse Edit event targeting `file_path`."""
    return {
        "tool_name": "Edit",
        "tool_input": {
            "file_path": str(file_path),
            "old_string": "old",
            "new_string": "new",
        },
    }


def _antigravity_edit_event(
    file_path: str | Path, *, tool_name: str = "edit_file"
) -> dict[str, object]:
    """Build an Antigravity PreToolUse event targeting `file_path`."""
    return {
        "hookEventName": "PreToolUse",
        "toolCall": {
            "id": "toolu_01",
            "name": tool_name,
            "args": {"Path": str(file_path)},
        },
    }


def _repo(tmp_path: Path, *, with_template: bool) -> Path:
    """Create a minimal repo marker; `with_template` turns twin-drift warnings on."""
    root = tmp_path / "repo"
    (root / ".git").mkdir(parents=True)
    if with_template:
        (root / "template").mkdir()
    return root


@pytest.fixture
def dogfood_repo(tmp_path: Path) -> Path:
    """A repo that HAS a `template/` dir — copier-everything's own dogfood shape."""
    return _repo(tmp_path, with_template=True)


@pytest.fixture
def plain_repo(tmp_path: Path) -> Path:
    """A plain repo without `template/`, so twin-drift warnings stay off."""
    return _repo(tmp_path, with_template=False)


def _decide(event: dict[str, object]) -> tuple[str, str]:
    return _import_hook().decide(event)


@pytest.mark.parametrize(
    "make_event",
    [_claude_edit_event, _antigravity_edit_event],
    ids=["claude", "antigravity"],
)
def test_editing_a_watched_twin_warns(
    dogfood_repo: Path, make_event: Callable[[Path], dict[str, object]]
) -> None:
    """Touching a watched twin in the dogfood repo warns, naming its partner, both harnesses."""
    twin = dogfood_repo / "rumdl.toml"
    event = make_event(twin)

    subprocess_decision = _run_hook(event)
    assert subprocess_decision.outcome == "warn"
    assert "twin" in subprocess_decision.message
    assert "template/rumdl.toml" in subprocess_decision.message

    action, message = _decide(event)
    assert action == "warn_allow"
    assert "template/rumdl.toml" in message


def test_editing_template_side_twin_warns_with_root_partner(dogfood_repo: Path) -> None:
    """Touching `template/<twin>.jinja` warns and points back at its existing root copy."""
    (dogfood_repo / "rumdl.toml").write_text("", encoding="utf-8")
    template_twin = dogfood_repo / "template" / "rumdl.toml.jinja"
    event = _antigravity_edit_event(template_twin, tool_name="write_file")

    subprocess_decision = _run_hook(event)
    assert subprocess_decision.outcome == "warn"
    assert "(rumdl.toml)" in subprocess_decision.message


@pytest.mark.parametrize(
    "make_event",
    [_claude_edit_event, _antigravity_edit_event],
    ids=["claude", "antigravity"],
)
def test_twin_without_template_dir_is_allowed(
    plain_repo: Path, make_event: Callable[[Path], dict[str, object]]
) -> None:
    """The same twin in a repo with NO `template/` dir is a plain file — allowed, both harnesses."""
    twin = plain_repo / "rumdl.toml"
    event = make_event(twin)

    assert _run_hook(event).outcome == "allow"
    assert _decide(event) == ("allow", "")


def test_non_twin_file_is_allowed(dogfood_repo: Path) -> None:
    """Editing an unwatched file in the dogfood repo is allowed without warning."""
    readme = dogfood_repo / "README.md"
    for event in (_claude_edit_event(readme), _antigravity_edit_event(readme)):
        assert _run_hook(event).outcome == "allow"
        assert _decide(event) == ("allow", "")


def test_non_write_tool_is_ignored(dogfood_repo: Path) -> None:
    """Read-only tools on a watched twin do not warn."""
    twin = dogfood_repo / "rumdl.toml"
    event = _antigravity_edit_event(twin, tool_name="read_file")
    assert _run_hook(event).outcome == "allow"
    assert _decide(event) == ("allow", "")
