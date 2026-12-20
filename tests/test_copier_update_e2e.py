# SPDX-FileCopyrightText: © 2026 Tyler Nivin
# SPDX-License-Identifier: MIT

"""End-to-end `copier update` tests for the v1.17.0 `.config/` → root migration."""

from __future__ import annotations

import json
import shutil
import subprocess
from typing import TYPE_CHECKING

import pytest
import yaml
from update_support import (
    PROJECT_DATA,
    ThrowawayTemplate,
    copy_v1_into_project,
    git,
    harden_repo,
    update_project_to_v2,
)

if TYPE_CHECKING:
    from pathlib import Path


def _build_v1_16_to_v1_17_template(template_dir: Path, tmpl_repo: Path) -> ThrowawayTemplate:
    """Build a synthetic v1.16.1 -> v1.17.0 repo exercising the .config/ -> root migration.

    v1.16.1 carries representative pre-relocation files (including `.config/ansible-lint.yml`,
    a pre-v1.17 `rumdl.toml` without Starlight settings, and a pre-v1.17 `typos.toml` header),
    while v1.17.0 is the current working tree.
    """
    tmpl_repo.mkdir()

    shutil.copy2(template_dir / "copier.yml", tmpl_repo / "copier.yml")
    shutil.copytree(template_dir / "template", tmpl_repo / "template")
    old_config_dir = tmpl_repo / "template" / ".config"
    old_config_dir.mkdir()
    relocated = [
        (".release-please-manifest.json.jinja", ".release-please-manifest.json.jinja"),
        ("release-please-config.json.jinja", "release-please-config.json.jinja"),
        ("licenserc.toml.jinja", "licenserc.toml.jinja"),
        ("lychee.toml.jinja", "lychee.toml.jinja"),
        ("rumdl.toml.jinja", "rumdl.toml.jinja"),
        ("typos.toml.jinja", "typos.toml.jinja"),
        (".yamllint.yaml.jinja", "yamllint.yaml.jinja"),
        (
            "{% if has_ansible %}.ansible-lint{% endif %}.jinja",
            "{% if has_ansible %}ansible-lint.yml{% endif %}.jinja",
        ),
    ]
    for new_name, old_name in relocated:
        shutil.move(tmpl_repo / "template" / new_name, old_config_dir / old_name)
    # Give v1.16.1 representative pre-v1.17 contents so Copier actually applies a 3-way diff
    # onto the relocated files rather than a no-op identical merge.
    # REUSE-IgnoreStart — template .jinja SPDX placeholders must not be parsed by reuse lint.
    (old_config_dir / "rumdl.toml.jinja").write_text(
        "# SPDX-FileCopyrightText: © {{ year }} {{ author_name }}\n"
        "# SPDX-License-Identifier: {{ license }}\n\n"
        "[global]\n"
        'disable = ["MD013", "MD033"]\n',
        encoding="utf-8",
    )
    (old_config_dir / "typos.toml.jinja").write_text(
        "# SPDX-FileCopyrightText: © {{ year }} {{ author_name }}\n"
        "# SPDX-License-Identifier: {{ license }}\n\n"
        "# Pre-v1.17 typos config (lived under .config/typos.toml).\n"
        "[files]\n"
        'extend-exclude = [".copier-answers.yml"]\n',
        encoding="utf-8",
    )
    # REUSE-IgnoreEnd
    (tmpl_repo / "template" / "mise.toml.jinja").unlink()

    git("init", "-q", cwd=tmpl_repo)
    harden_repo(tmpl_repo)
    git("add", "-A", cwd=tmpl_repo)
    git("commit", "-q", "-m", "v1.16.1: pre-relocation layout", cwd=tmpl_repo)
    git("tag", "v1.16.1", cwd=tmpl_repo)

    shutil.rmtree(tmpl_repo / "template")
    shutil.copy2(template_dir / "copier.yml", tmpl_repo / "copier.yml")
    shutil.copytree(template_dir / "template", tmpl_repo / "template")
    git("add", "-A", cwd=tmpl_repo)
    git("commit", "-q", "-m", "v1.17.0: root configs + mise", cwd=tmpl_repo)
    git("tag", "v1.17.0", cwd=tmpl_repo)

    return ThrowawayTemplate(root=tmpl_repo, v1_tag="v1.16.1", v2_tag="v1.17.0")


def test_v1_17_migration_preserves_relocated_configs(
    template_dir: Path,
    tmp_path: Path,
) -> None:
    """v1.17.0 _migrations moves .config/* to root before 3-way merge so user edits survive."""
    template = _build_v1_16_to_v1_17_template(template_dir, tmp_path / "template")
    project = tmp_path / "project"
    ansible_data = {**PROJECT_DATA, "contains_ansible": True, "ansible_kind": "playbooks"}
    copy_v1_into_project(template, project, data=ansible_data)

    # Simulate a real downstream repo: release-please bumped version + custom typos ignore
    # + custom ansible-lint note.
    (project / ".config" / ".release-please-manifest.json").write_text('{\n  ".": "1.4.2"\n}\n')
    typos = project / ".config" / "typos.toml"
    typos.write_text(
        typos.read_text() + '\n[default.extend-words]\nmycustomword = "mycustomword"\n'
    )
    ansible_lint = project / ".config" / "ansible-lint.yml"
    assert ansible_lint.is_file()
    ansible_lint.write_text(ansible_lint.read_text() + "\n# downstream ansible-lint note\n")
    git("add", "-A", cwd=project)
    git("commit", "-q", "-m", "chore: simulate downstream customizations", cwd=project)

    update_project_to_v2(template, project, data=ansible_data)

    assert not (project / ".config").exists(), ".config/ should be emptied and removed on update"
    assert (project / "mise.toml").is_file()
    assert (project / ".yamllint.yaml").is_file()
    assert (project / ".ansible-lint").is_file()

    # `.release-please-manifest.json` is excluded on update, so downstream version relocates clean.
    manifest_text = (project / ".release-please-manifest.json").read_text(encoding="utf-8")
    assert "<<<<<<<" not in manifest_text, f"manifest should not conflict:\n{manifest_text}"
    assert json.loads(manifest_text) == {".": "1.4.2"}

    yamllint_text = (project / ".yamllint.yaml").read_text(encoding="utf-8")
    assert "<<<<<<<" not in yamllint_text
    assert isinstance(yaml.safe_load(yamllint_text), dict)

    # Downstream edits survive relocation at the new root paths instead of being silently deleted.
    assert 'mycustomword = "mycustomword"' in (project / "typos.toml").read_text(encoding="utf-8")
    assert "# downstream ansible-lint note" in (project / ".ansible-lint").read_text(
        encoding="utf-8"
    )


def test_v1_17_migration_aborts_on_config_collision(
    template_dir: Path,
    tmp_path: Path,
) -> None:
    """When both legacy .config/<file> and root <file> exist, v1.17.0 aborts without deleting."""
    template = _build_v1_16_to_v1_17_template(template_dir, tmp_path / "template")
    project = tmp_path / "project"
    copy_v1_into_project(template, project)

    (project / ".config" / ".release-please-manifest.json").write_text('{\n  ".": "1.4.2"\n}\n')
    (project / ".release-please-manifest.json").write_text('{\n  ".": "9.9.9"\n}\n')
    git("add", "-A", cwd=project)
    git("commit", "-q", "-m", "chore: introduce colliding root manifest", cwd=project)

    with pytest.raises(subprocess.CalledProcessError):
        update_project_to_v2(template, project)

    assert json.loads(
        (project / ".config" / ".release-please-manifest.json").read_text(encoding="utf-8")
    ) == {".": "1.4.2"}
