# SPDX-FileCopyrightText: © 2026 Tyler Nivin
# SPDX-License-Identifier: MIT

"""Build and conditional-gating tests for the include_docs_site (Starlight + Bun) module."""

from __future__ import annotations

import os
import shutil
import subprocess
import tomllib
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

    import pytest


def test_docs_site_files_absent_when_disabled(
    template_dir: Path,
    tmp_path_factory: pytest.TempPathFactory,
    render_template: Callable[..., Path],
) -> None:
    """include_docs_site: false omits the docs scaffold, docs workflow, and bun wiring."""
    project_dir = render_template(
        template_dir,
        tmp_path_factory.mktemp("rendered_no_docs_site"),
        data={"project_name": "Docs Site Off", "include_docs_site": False},
        skip_tasks=True,
    )
    assert not (project_dir / "docs").exists()
    assert not (project_dir / ".github" / "workflows" / "docs.yml").exists()

    mise_toml = tomllib.loads((project_dir / "mise.toml").read_text())
    assert "bun" not in mise_toml["tools"]
    assert "docs:build" not in mise_toml["tasks"]


def test_starlight_site_builds_cleanly(
    template_dir: Path,
    tmp_path_factory: pytest.TempPathFactory,
    render_template: Callable[..., Path],
) -> None:
    """End-to-end: a freshly rendered Starlight scaffold installs and builds via mise + bun."""
    mise_bin = shutil.which("mise")
    assert mise_bin is not None, "mise must be on PATH"

    project_dir = render_template(
        template_dir,
        tmp_path_factory.mktemp("starlight_build"),
        data={
            "project_name": "Starlight Smoke",
            "project_description": 'Smoke test: "quotes" and back\\slash',
        },
        skip_tasks=True,
    )
    env = {**os.environ, "MISE_TRUSTED_CONFIG_PATHS": str(project_dir)}
    install = subprocess.run(  # noqa: S603
        [mise_bin, "x", "--", "bun", "install", "--cwd", "docs"],
        cwd=project_dir,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert install.returncode == 0, f"bun install failed:\n{install.stdout}\n{install.stderr}"
    assert (project_dir / "docs" / "bun.lock").is_file()

    build = subprocess.run(  # noqa: S603
        [mise_bin, "run", "docs:build"],
        cwd=project_dir,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert build.returncode == 0, f"mise run docs:build failed:\n{build.stdout}\n{build.stderr}"
    assert (project_dir / "docs" / "dist" / "index.html").is_file()
    assert (project_dir / "docs" / "dist" / "404.html").is_file()
