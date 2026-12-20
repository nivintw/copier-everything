# SPDX-FileCopyrightText: © 2026 Tyler Nivin
# SPDX-License-Identifier: MIT

"""Verify `.github/renovate.json5`'s custom regex managers match pins in `template/**/*.jinja`."""

from __future__ import annotations

import json
import re
import tomllib
from typing import TYPE_CHECKING

import pyjson5

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

    import pytest


def _tracked_deps(config: dict, template_dir: Path, rel: str) -> set[str]:
    """Return every depName extracted from `rel` by `.github/renovate.json5`'s customManagers."""
    text = (template_dir / rel).read_text()
    found: set[str] = set()
    for manager in config["customManagers"]:
        if not any(re.search(p.strip("/"), rel) for p in manager["managerFilePatterns"]):
            continue
        for pattern in manager["matchStrings"]:
            # Renovate runs custom regex matchStrings against the whole file without multiline mode
            # and writes named groups as (?<name>).
            for match in re.finditer(pattern.replace("(?<", "(?P<"), text):
                dep = match.groupdict().get("depName") or manager.get("depNameTemplate")
                if dep:
                    found.add(dep)
    return found


def test_template_repo_management_pins_are_tracked(template_dir: Path) -> None:
    """Custom regex managers extract nivintw/repo-management from all template pin sites."""
    config = pyjson5.decode((template_dir / ".github/renovate.json5").read_text())
    for rel in (
        "template/.github/renovate.json5.jinja",
        "template/.github/workflows/renovate.yml.jinja",
        "template/.github/workflows/{% if include_docs_site %}docs.yml{% endif %}.jinja",
    ):
        assert "nivintw/repo-management" in _tracked_deps(config, template_dir, rel), (
            f"no manager tracks the repo-management pin in {rel}"
        )


def test_template_mise_and_twine_pins_are_tracked(
    template_dir: Path,
    tmp_path_factory: pytest.TempPathFactory,
    render_template: Callable[..., Path],
) -> None:
    """Renovate regex managers extract every tool rendered in template/mise.toml.jinja and twine."""
    config = pyjson5.decode((template_dir / ".github/renovate.json5").read_text())

    rendered = render_template(
        template_dir,
        tmp_path_factory.mktemp("renovate_mise_all"),
        data={
            "project_name": "All Mise Tools",
            "contains_python": True,
            "include_docker": True,
            "include_terraform": True,
            "include_helm": True,
            "include_docs_site": True,
        },
        skip_tasks=True,
    )
    rendered_tools = tomllib.loads((rendered / "mise.toml").read_text())["tools"]
    registry_aliases = {"bun": "oven-sh/bun", "prek": "j178/prek", "uv": "astral-sh/uv"}
    expected_mise = {registry_aliases.get(key, key.split(":", 1)[-1]) for key in rendered_tools}

    mise_deps = _tracked_deps(config, template_dir, "template/mise.toml.jinja")
    assert mise_deps == expected_mise, (
        f"mise.toml.jinja Renovate tracking mismatch: tracked={sorted(mise_deps)}, "
        f"rendered={sorted(expected_mise)}"
    )

    docs_pkg_rel = "template/{% if include_docs_site %}docs{% endif %}/package.json.jinja"
    rendered_docs_deps = set(
        json.loads((rendered / "docs" / "package.json").read_text())["dependencies"]
    )
    tracked_docs_deps = _tracked_deps(config, template_dir, docs_pkg_rel)
    assert tracked_docs_deps == rendered_docs_deps, (
        f"docs/package.json.jinja Renovate tracking mismatch: "
        f"tracked={sorted(tracked_docs_deps)}, rendered={sorted(rendered_docs_deps)}"
    )

    publish_rel = "template/.github/workflows/{% if publish_to_pypi %}publish.yml{% endif %}.jinja"
    publish_deps = _tracked_deps(config, template_dir, publish_rel)
    assert "twine" in publish_deps, "twine pin in publish.yml.jinja is not tracked by Renovate"
