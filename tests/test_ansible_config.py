# SPDX-FileCopyrightText: © 2026 Tyler Nivin
# SPDX-License-Identifier: MIT

"""Static config-content invariants for the generated ansible.cfg.

ansible-lint's static analysis doesn't resolve or require a working inventory, so it wouldn't
catch a missing `inventory =` setting (nor would it catch a regression reintroducing one).
"""

from __future__ import annotations

import configparser
import os
import shutil
import subprocess
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

    import pytest


def test_ansible_cfg_sets_inventory_path(
    template_dir: Path,
    output_dir_module_scope: Path,
    render_template: Callable[..., Path],
) -> None:
    """Verify ansible.cfg sets an inventory path for the playbooks quickstart.

    The documented `ansible-playbook playbooks/site.yml` quickstart needs `inventory =` under
    [defaults], or it silently falls back to Ansible's implicit localhost-only inventory
    instead of the scaffolded inventory/ directory.
    """
    project_dir = render_template(
        template_dir,
        output_dir_module_scope,
        data={
            "project_name": "Ansible Playbooks",
            "project_description": "ansible playbook project shape",
            "test_frameworks": [],
            "contains_python": False,
            "contains_ansible": True,
            "ansible_kind": "playbooks",
        },
        skip_tasks=True,
    )
    config = configparser.ConfigParser()
    config.read(project_dir / "ansible.cfg")
    assert config.get("defaults", "inventory") == "./inventory"


def test_ansible_reuse_and_shell_hooks_pass_on_ansible_file_types(
    template_dir: Path,
    tmp_path_factory: pytest.TempPathFactory,
    render_template: Callable[..., Path],
) -> None:
    """End-to-end #246 + #248: hawkeye, reuse, and shell hooks pass on planted Ansible files."""
    mise_bin = shutil.which("mise")
    git_bin = shutil.which("git")
    assert mise_bin is not None, "mise must be on PATH"
    assert git_bin is not None, "git must be on PATH"

    project_dir = render_template(
        template_dir,
        tmp_path_factory.mktemp("ansible_reuse_lint"),
        data={
            "project_name": "Ansible Reuse Lint",
            "project_description": "ansible reuse lint verification",
            "test_frameworks": [],
            "contains_python": False,
            "contains_ansible": True,
            "ansible_kind": "playbooks",
        },
        skip_tasks=True,
    )
    # Plant all four Ansible file shapes (#246) including a non-executable shebang .j2 with
    # raw Jinja syntax that would fail check-shebang-scripts-are-executable / shellcheck / shfmt
    # if exclude_types: [jinja] were broken (#248).
    (project_dir / "templates").mkdir()
    (project_dir / "templates" / "deploy.sh.j2").write_text("#!/bin/bash\necho '{{ msg }}'\n")
    (project_dir / "inventory" / "group_vars").mkdir(parents=True, exist_ok=True)
    (project_dir / "inventory" / "group_vars" / "all").write_text("env: prod\n")
    (project_dir / "inventory" / "host_vars").mkdir(parents=True, exist_ok=True)
    (project_dir / "inventory" / "host_vars" / "node1").write_text("role: web\n")
    (project_dir / "secrets.yml.example").write_text("api_key: changeme\n")

    subprocess.run([git_bin, "init", "-q"], cwd=project_dir, check=True)  # noqa: S603
    subprocess.run([git_bin, "add", "-A"], cwd=project_dir, check=True)  # noqa: S603

    env = {**os.environ, "MISE_TRUSTED_CONFIG_PATHS": str(project_dir)}
    hawkeye = subprocess.run(  # noqa: S603
        [mise_bin, "x", "--", "hawkeye", "check"],
        cwd=project_dir,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert hawkeye.returncode == 0, (
        f"hawkeye check failed on Ansible file types:\n{hawkeye.stdout}\n{hawkeye.stderr}"
    )

    for hook_id in ("reuse", "check-shebang-scripts-are-executable", "shellcheck", "shfmt"):
        res = subprocess.run(  # noqa: S603
            [mise_bin, "x", "--", "prek", "run", hook_id, "--all-files"],
            cwd=project_dir,
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        assert res.returncode == 0, (
            f"prek hook `{hook_id}` failed on Ansible file types:\n{res.stdout}\n{res.stderr}"
        )
