<!--
SPDX-FileCopyrightText: © 2026 Tyler Nivin
SPDX-License-Identifier: MIT
-->

<!-- rumdl-disable-file MD033 MD041 -->

<div align="center">

# copier-everything

**_The starting point for every project I build — clone the baseline, add the modules you need._**

A [Copier](https://copier.readthedocs.io) template that scaffolds a new repo with a
batteries-included quality baseline, plus opt-in modules for Python, Ansible, Terraform, Docker,
and Helm.

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

📖 **[Full documentation →](https://nivintw.github.io/copier-everything/)** — template
questions, modules, the quality baseline, usage, and the design model.

</div>

---

## ⚡ Quick start

```bash
# one-off (uvx) — no install needed
uvx copier copy --trust https://github.com/nivintw/copier-everything path/to/new-project

# or, if you keep copier as a uv tool
copier copy --trust https://github.com/nivintw/copier-everything path/to/new-project
```

Answer the prompts (project name, author, license, and which modules to include) and
Copier renders the project. `--trust` lets the post-copy tasks run (`git init`, `mise trust`,
`uv sync`, first commit, `prek install`); omit it and Copier prints those steps for you to run
by hand.

To pull template updates into a project later:

```bash
cd path/to/new-project
copier update
```

---

## 🧱 What you always get (the baseline)

The cross-cutting quality infrastructure, lifted from
[`nivintw/dotfiles`](https://github.com/nivintw/dotfiles) and de-personalized:

| Piece | What it gives you |
| --- | --- |
| **mise toolchain** (`mise.toml`) | Single source of truth for repo-level CLIs (`uv`, `prek`, `hawkeye`, `taplo`, plus module CLIs like `osv-scanner`, `trivy`, `helm`) and standard tasks (`setup`, `test`, `gate`, `check`) — used identically locally and in CI (`jdx/mise-action`). Python itself stays `uv`-managed. |
| **prek hooks** (`.pre-commit-config.yaml`) | Git hygiene, secret scanning (gitleaks), spelling (typos), markdown (rumdl), YAML validation + style (yamllint), license headers, shell lint + format (shellcheck, shfmt), and workflow lint + security-audit (actionlint, zizmor) — run identically locally and in CI via `mise run gate`. |
| **REUSE licensing** (`licenserc.toml`, `REUSE.toml`, `LICENSES/`) | Every file carries an SPDX header; `hawkeye` maintains them automatically, `reuse` verifies. |
| **CI** (`.github/workflows/`) | Each generated repo gets a reusable `ci.yml` gate called by `pr.yml` (every PR) and `main.yml` (push to main → release-please). Every action is SHA-pinned with a version comment, `jdx/mise-action` installs the tools from `mise.toml`, and each standalone release binary CI installs by hand (gitleaks, kubeconform, bats) is pinned **and SHA256/commit-verified** before use (a Renovate `postUpgradeTask` runs `scripts/refresh-binary-checksums.sh` to keep the hashes in sync on bumps, folding the fix into Renovate's own commit). The template itself uses the same shape — a reusable root `ci.yml` called by `pr.yml` and `main.yml` (which also runs release-please) (see `tests/`). |
| **Renovate** (`.github/renovate.json5` + `.github/workflows/renovate.yml`) | Runs Renovate in each repo through repo-management's reusable workflow, with every rule in repo-management's shared config; the repo carries only a shim and the triggers, both pinned to one repo-management release. An `approve-bot-prs.yml` workflow auto-approves the repo's own bot PRs (Renovate, release-please; keyed to the `CI_APP_SLUG` repo variable) so those unattended flows survive a ruleset that requires approving reviews — approval isn't merge; required checks still gate (self-disabling until the variable is set). Complementing it, `dependabot-auto-merge.yml` is the *security floor* to Renovate's freshness ceiling: it auto-merges every Dependabot security PR once the required checks pass (no severity gate) (no `dependabot.yml` ships — security-only; inert until you enable Dependabot security updates). |
| **Security scanning** | Dependency-CVE scanning (`uv audit`, `osv-scanner`), Terraform IaC misconfig (`checkov`, `trivy`), Dockerfile lint + misconfig (`hadolint`, `trivy config`) and image-layer CVEs (`trivy image`, in CI), Ansible playbook lint (`ansible-lint`) — wired wherever the matching shape/module is present. |
| **Link checking** (`link-check.yml`) | `lychee` checks the Markdown docs for dead links (configured via root `lychee.toml`). A separate CI workflow (not the deterministic gate) since it's a network operation — make `ci` required in branch protection, leave `link-check` advisory. |
| **Conventional Commits + release-please** (`.cz.toml`, `release-please-config.json`) | Plain Conventional Commits enforced at commit-msg time (commitizen, in `.cz.toml`); release-please derives the version + `CHANGELOG.md` from commit history and publishes via an auto-merged Release PR — continuous releases once checks pass (→ `vX.Y.Z` tag + GitHub Release). If the ruleset requires approving reviews, `approve-bot-prs.yml` (see the Renovate row) keeps Release PRs flowing. Language-agnostic — present even with no Python. |
| **Governance files** | `CODEOWNERS`, `SECURITY.md`, `CONTRIBUTING.md`, a PR template, and YAML issue forms — every repo starts with the standard hygiene/DX baseline. A `label-hygiene.yml` workflow clears `status:*` progression labels when an issue closes (self-disabling — a no-op for repos that don't use the taxonomy). |
| **uv + ruff** (Python shapes) | When the project has Python, `pyproject.toml` hosts the ruff/ty/pytest config and a uv-managed dev environment; source shapes get a `pytest-cov` coverage gate (`--cov-fail-under`). A no-Python repo ships no `pyproject.toml`. |
| **Editor setup** (`.editorconfig`, `.vscode/`, `typos.toml`, `rumdl.toml`) | Editor + linter config that agrees with the hooks. `.editorconfig` is the editor-agnostic baseline; `.vscode/{settings,extensions}.json` layer VS Code format-on-save and a recommended-extension list curated to the modules the project enables. |

## 🧩 Shape & modules

The Python/testing shape is set by three decoupled levers, so you can scaffold an
installable package, a pyproject-only-for-pytest repo, a pytest + bats repo (the
`dotfiles` model), or a no-Python repo with no `pyproject.toml` at all:

| Question | Scaffolds |
| --- | --- |
| `test_frameworks` (`pytest`/`bats`) | the `tests/` suites; empty ⇒ no `tests/`. `pytest` implies Python |
| `python_source` | `src/<package>` Python source + src assumptions in `pyproject.toml` |
| `is_package` | `[build-system]` + distribution metadata (installable/publishable) |
| `contains_ansible` + `ansible_kind` | `ansible.cfg`, `requirements.yml`, `.ansible-lint` + kind-specific layout (`collection` → `galaxy.yml` + `molecule/`; `role` → `meta/main.yml` + `molecule/`; `playbooks` → `inventory/` + `playbooks/`); ansible-lint prek hook (pyproject-free); Molecule for collection/role; Galaxy publish support |
| `include_terraform` | `terraform/` with `versions.tf`, `variables.tf`, `outputs.tf`, `main.tf` + `terraform fmt`/`validate`/`tflint` and `checkov`/`trivy` IaC scanning |
| `include_docker` | `Dockerfile` (non-root), `.dockerignore`, `compose.yaml` + `hadolint`/`trivy config` lint and a `trivy image` CVE scan in CI |
| `include_helm` | A starter Helm chart under `helm/<slug>/` + `helm lint` and `kubeconform` manifest validation (CI) |
| `include_sql` | `sql/` with a dialect-aware `.sqlfluff` + `sqlfluff` lint/fix (optional dbt templater) |
| `include_devcontainer` | `.devcontainer/devcontainer.json` for Codespaces / VS Code |
| `include_docs_site` (default `true`, opt-**out**) | Isolated Astro Starlight + Bun site under `docs/` (`package.json`, `bunfig.toml`, `astro.config.mjs`, starter `index.mdx` / `404.md`), `bun` + `docs:*` tasks in `mise.toml`, and a `docs.yml` PR-build + GitHub Pages deploy workflow |

The baseline (prek hooks, REUSE licensing, Conventional-Commit linting + release-please
releases, CI) is language-agnostic and ships with every shape. See
[the design model](https://nivintw.github.io/copier-everything/design/) for the details.

---

## 🗂️ Template layout

- **`copier.yml`** — questions, module toggles, post-copy `_tasks`.
- **`template/`** — the rendered project tree (`_subdirectory`). Conditional dirs use
  `{% raw %}{% if <condition> %}...{% endif %}{% endraw %}` in their names; templated
  files end in `.jinja`.
- **`tests/`** — copier-everything's own test suite: `render-matrix.sh` renders every
  `answers/*.yml` shape and runs the full gate. Wired into CI.
- **`docs/`** — the published documentation site, including the design model (served at
  [nivintw.github.io/copier-everything](https://nivintw.github.io/copier-everything/) via
  GitHub Pages), generated with `/dev-kit:generate-docs`.

## 🛠️ Developing this template

This repo dogfoods its own baseline. Install the pinned CLIs via `mise`, bootstrap the dev
environment and hooks once, then commit via a branch:

```bash
mise trust && mise install
mise run setup                    # uv sync + wire up pre-commit & commit-msg hooks
mise run check                    # run pytest + full prek quality gate
mise run matrix                   # render & gate every tests/answers/*.yml shape
```

> **Single toolchain source of truth:** `mise.toml` pins the repo-level CLIs locally and in CI
> (`jdx/mise-action`); git-backed hooks self-bootstrap through `prek` — see
> [mise-installed tools](docs/src/content/docs/baseline.md#mise-installed-tools).

Commits use plain Conventional Commits (no gitmoji — release-please can't parse a leading
emoji). The template repo itself is versioned by `main.yml` (release-please): push to `main`
runs the gate, then maintains a Release PR that auto-merges (rebase) once checks pass, cutting
the `vX.Y.Z` tag consumers pin with `copier copy --vcs-ref` / `copier update`.

## 📄 License

[MIT](LICENSE).
