# SPDX-FileCopyrightText: © 2026 Tyler Nivin
# SPDX-License-Identifier: MIT

"""Ensure byte-identical dogfood twins and shared mise tool pins stay in sync with `template/`.

`TRIVIALLY_EQUAL` is shared with `scripts/resync_twins.py` (which re-renders and copies these
exact files over root).
"""

from __future__ import annotations

import tomllib
from typing import TYPE_CHECKING

import pytest

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

# Must be byte-for-byte identical between this repo's root and a render.
TRIVIALLY_EQUAL = {
    "rumdl.toml",
    ".yamllint.yaml",
    ".github/workflows/approve-bot-prs.yml",
    ".github/workflows/dependabot-auto-merge.yml",
    ".github/workflows/renovate.yml",
    ".github/actionlint.yaml",
    "scripts/check-binary-pins.sh",
    ".github/workflows/label-hygiene.yml",
    "LICENSE",
    "LICENSES/MIT.txt",
    "docs/bunfig.toml",
    "docs/package.json",
    "docs/tsconfig.json",
    "docs/public/favicon.svg",
    "docs/src/assets/logo.svg",
    "docs/src/content.config.ts",
    "docs/src/content/docs/404.md",
    "docs/src/styles/custom.css",
}


@pytest.fixture(scope="module")
def generated_project_dir(
    template_dir: Path,
    output_dir_module_scope: Path,
    render_template: Callable[..., Path],
) -> Path:
    """Render the dogfood shape (pytest, no python source) for twin comparison."""
    return render_template(
        template_dir,
        output_dir_module_scope,
        data={
            "project_name": "copier-everything",
            "python_source": False,
            "author_name": "Tyler Nivin",
            "author_email": "tyler@nivin.tech",
            "repo_owner": "nivintw",
            "year": 2026,
        },
        skip_tasks=True,
    )


def test_trivially_equal_files(template_dir: Path, generated_project_dir: Path) -> None:
    """Files that must be byte-for-byte identical between root and a render."""
    for relative_path in sorted(TRIVIALLY_EQUAL):
        root_text = (template_dir / relative_path).read_text()
        render_text = (generated_project_dir / relative_path).read_text()
        assert root_text == render_text, (
            f"{relative_path} is not synced (raw content differs)! "
            "Run `uv run python scripts/resync_twins.py` to copy the render over root."
        )


def test_mise_toml(template_dir: Path, generated_project_dir: Path) -> None:
    """Shared tool pins in root mise.toml and template/mise.toml.jinja match."""
    root_tools = tomllib.loads((template_dir / "mise.toml").read_text())["tools"]
    render_tools = tomllib.loads((generated_project_dir / "mise.toml").read_text())["tools"]

    shared = set(root_tools) & set(render_tools)
    mismatches = {
        k: (root_tools[k], render_tools[k])
        for k in sorted(shared)
        if root_tools[k] != render_tools[k]
    }
    assert not mismatches, f"mise.toml tool pins drifted between root and template: {mismatches}"
