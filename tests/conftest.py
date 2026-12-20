# SPDX-FileCopyrightText: © 2026 Tyler Nivin
# SPDX-License-Identifier: MIT

"""Pytest fixtures for the template-rendering tests.

`template_dir` is the repo root (where copier.yml lives); copier reads `_subdirectory:
template` from there. `render_template` is the shared render helper both test modules use.
"""

from __future__ import annotations

import os
from typing import TYPE_CHECKING

import pytest

if TYPE_CHECKING:
    from collections.abc import Callable, Generator
    from pathlib import Path


@pytest.fixture(scope="session", autouse=True)
def _isolate_mise_state_dir(tmp_path_factory: pytest.TempPathFactory) -> Generator[None]:
    """Keep `mise trust` calls in tests from leaking dead temp paths into ~/.local/state/mise.

    MISE_STATE_DIR holds trusted-configs while MISE_DATA_DIR (untouched) keeps sharing the
    host's already-installed tools cache.
    """
    state_dir = tmp_path_factory.mktemp("mise_state")
    prev = os.environ.get("MISE_STATE_DIR")
    os.environ["MISE_STATE_DIR"] = str(state_dir)
    try:
        yield
    finally:
        if prev is None:
            os.environ.pop("MISE_STATE_DIR", None)
        else:
            os.environ["MISE_STATE_DIR"] = prev


@pytest.fixture(scope="session")
def template_dir() -> Path:
    """Path to the template repo root (the directory holding copier.yml)."""
    from pathlib import Path  # noqa: PLC0415

    return Path(__file__).parent.parent


@pytest.fixture(scope="module")
def output_dir_module_scope(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """A module-scoped temporary output directory (render once, reuse across a module)."""
    return tmp_path_factory.mktemp("rendered_template_module_scope")


@pytest.fixture(scope="session")
def render_template() -> Callable[..., Path]:
    """Return the shared render helper (see tests/render_support.py::render).

    Delegates to the importable module rather than re-implementing the render, so non-test code
    (scripts/resync_twins.py) renders through the exact same invariants. tests/test_render_module.py
    guards against this fixture drifting away from the module.
    """
    from render_support import render  # noqa: PLC0415

    return render
