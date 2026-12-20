---
title: "Modules & levers"
description: "Decoupled opt-in scaffolding for Python, Ansible, Astro Starlight docs, Terraform, Docker, Helm, SQL (+ dbt), and Dev Containers."
---

Seven decoupled opt-in modules sit on top of the [always-on quality baseline](/copier-everything/baseline/).
Each is gated behind a single `copier.yml` question — answer yes and you get the files,
hooks, and CI steps; answer no and none of that baggage enters your repo.

:::note[How modules relate to the baseline]
The [quality baseline](/copier-everything/baseline/) — prek hooks, REUSE licensing, Conventional Commits,
hardened CI, Renovate, and secret/vulnerability scanning — is always on. The modules on
this page are purely additive: they layer extra files and hooks on top without touching
the baseline configuration.
:::

## The modules at a glance

<div class="grid cards" markdown>

-   :material-language-python:{ .lg .middle } **[Python levers](#python-levers)**

    ---

    A five-deep dependency chain: test frameworks → Python detection → source layout →
    package build → PyPI publish. Each lever is only asked when its parent is true.

-   :material-cube-outline:{ .lg .middle } **[Terraform](#terraform)**

    ---

    A `terraform/` stub with fmt, validate, tflint, checkov, and trivy IaC scanning — all
    gated on `include_terraform`.

-   :material-cube-outline:{ .lg .middle } **[Docker](#docker)**

    ---

    Dockerfile, `.dockerignore`, and `compose.yaml` with hadolint + trivy config hooks and a
    CI image-layer CVE scan.

-   :material-cube-outline:{ .lg .middle } **[Helm](#helm)**

    ---

    A starter chart under `helm/<project_slug>/`, a helm-lint gate hook, and kubeconform
    manifest validation in CI.

-   :material-database-outline:{ .lg .middle } **[SQL](#sql)**

    ---

    A `sql/` directory with sqlfluff fix + lint hooks, a dialect selector, and an optional
    dbt templater.

-   :material-robot-outline:{ .lg .middle } **[Ansible](#ansible)**

    ---

    A first-class `contains_ansible` cascade — three archetypes (`collection`, `role`,
    `playbooks`), ansible-lint, and Molecule CI — orthogonal to Python.

-   :material-laptop:{ .lg .middle } **[Dev Container](#dev-container)**

    ---

    `.devcontainer/devcontainer.json` pre-wired to the Microsoft Python or Debian base image,
    with VS Code extensions.

-   :material-book-open-page-variant-outline:{ .lg .middle } **[Docs Site](#docs-site)**

    ---

    An Astro Starlight + Bun scaffold under `docs/` (`package.json`, `astro.config.mjs`,
    `bunfig.toml`, starter `index.mdx` / `404.md`, and a GitHub Pages build/deploy workflow)
    — on by default, unlike every module above.

</div>

## Python levers

Python is not a single yes/no toggle. Three independent choices — "do I have Python?", "do I
have Python *source*?", and "do I build a distribution?" — collapse to a single boolean in
most templates but are genuinely orthogonal here. copier-everything models them as a
dependency chain: each lever is only asked when its parent is on.

```text
test_frameworks ──(pytest selected?)──┐
                                      │ either lever forces
contains_python ──────────────────────┴──► has_python [hidden, computed]
"Does this project contain Python?"         = contains_python OR pytest selected
                                                       │
                                              ┌────────┴────────────┐
                                              │  when: has_python   │
                                              ▼                     ▼
                                       python_source          python_version
                                       "src/<pkg> layout?"   "Minimum MAJOR.MINOR"
                                              │
                                     ┌────────┴──────────┐
                                     │ when: python_source│
                                     ▼                    ▼
                                is_package          python_package
                                "build + dist?"     "import name"
                                     │
                                     │  when: is_package
                                     ▼
                              publish_to_pypi
                         ".github/workflows/publish.yml"
```

### Lever reference

| Question | Type | Default | Asked when | What it gates |
| --- | --- | --- | --- | --- |
| `test_frameworks` | multiselect | `[pytest]` | Always | `tests/` directory; selecting `pytest` forces `has_python` true even if `contains_python` is answered no. |
| `contains_python` | bool | `true` if pytest selected | Always | Enables the Python stack when you have Python but no test suite (e.g. a Python script repo without pytest). Feeds into `has_python`. |
| `has_python` | computed | `contains_python OR pytest` | Never (hidden) | The single guard everything Python gates on. Ensures pytest's tooling deps are never dropped by a stray `contains_python=no` answer. |
| `python_version` | str | `3.14` | `has_python` | Sets `requires-python` in `pyproject.toml` and ruff's `target-version`. Must be `MAJOR.MINOR` only (e.g. `3.14`). |
| `python_source` | bool | `has_python` | `has_python` | Renders `src/<python_package>/`, sets `[tool.uv] package = true`, adds `[build-system]` (hatchling), and enables the `pytest-cov` coverage gate. |
| `python_package` | str | `project_slug` (dashes → underscores) | `python_source` | The Python import name. Feeds into `src/<python_package>/__init__.py`, hatchling's wheel target, and the pytest coverage flag. |
| `is_package` | bool | `python_source` | `python_source` | Adds distribution metadata (`readme`, `classifiers`) to `pyproject.toml`. The `[build-system]` block is present for all `python_source` shapes; `is_package` just enriches the publishable metadata and gates `publish_to_pypi`. |
| `publish_to_pypi` | bool | `is_package` | `is_package` | Emits `.github/workflows/publish.yml`: fires on each GitHub Release and drives build once → publish to TestPyPI → smoke-install the built wheel → publish to PyPI, each publish stage in its own OIDC Trusted Publishing environment (no long-lived secret). When `false`, the package's `classifiers` instead carry `Private :: Do Not Upload` — PyPI rejects any upload bearing it server-side, so an accidental `uv publish` / `twine upload` of this deliberately-unpublished package fails at the index rather than leaking it. |

### Generated files

| File | Condition | Notes |
| --- | --- | --- |
| `pyproject.toml` | `has_python` | Always present when Python is on. Holds ruff, ty, pytest config; `[build-system]` and `[tool.uv] package = true` when `python_source`; distribution metadata when `is_package`. |
| `.python-version` | `has_python` | Pins the managed Python version for uv; mirrors `python_version`. |
| `src/<python_package>/__init__.py` | `python_source` | Minimal package init. Hatchling's wheel target is `src/<python_package>`. |
| `tests/test_smoke.py` | `pytest` in `test_frameworks` | A placeholder smoke test so pytest is green on arrival. |
| `tests/conftest.py` | `pytest` in `test_frameworks` AND NOT `python_source` | Needed for the pytest-only-no-src shape where there is no installable package. |
| `tests/smoke.bats` | `bats` in `test_frameworks` | Placeholder shell test for the bats suite. |
| `.github/workflows/publish.yml` | `publish_to_pypi` | Fires on `release: published`. Builds once, rehearses on TestPyPI, smoke-installs the wheel, then publishes to PyPI — each stage in its own OIDC Trusted Publishing environment (`testpypi` / `pypi`); one-time environment + Trusted Publisher setup required (see the generated README). Skips on forks via a `fork == false` guard. |

### Hooks & CI steps

| Hook / step | Condition | Where | What it does |
| --- | --- | --- | --- |
| `ruff-check` + `ruff-format` | `has_python` | prek gate | Lint (with `--fix`) and format Python. Ruff config lives in `pyproject.toml [tool.ruff]`, targeting `python_version`. |
| `validate-pyproject` | `has_python` | prek gate | Validates `pyproject.toml` against the full schema store (including ruff, uv, hatchling sections). |
| `ty` | `has_python` | prek gate (`mise x -- uv`) | Type-checks with `uv run ty check .` (system hook using `mise.toml`-pinned `uv`). |
| `uv-lock` | `has_python` | prek gate | Keeps `uv.lock` in sync with `pyproject.toml`. |
| `uv-audit` | `has_python` | prek gate (`mise x -- uv`) | Scans resolved dependencies against PyPA advisory database. Runs on changes to `pyproject.toml` or `uv.lock`. |
| `osv-scanner` | `has_python` | prek gate (`mise x -- osv-scanner`) | Cross-checks `uv.lock` against the OSV database. Pinned in `mise.toml`. |
| `pytest` with coverage gate | `python_source` + `pytest` in `test_frameworks` | `mise run test` + CI | Pytest runs with `--cov=<python_package> --cov-fail-under=80` (configured in `[tool.pytest.ini_options] addopts`). The coverage gate only applies to `python_source` shapes — a pytest-only-no-src repo has no package to measure. |

:::tip[The four canonical Python shapes]

1. **Installable package** — `python_source=true, is_package=true`: `src/<pkg>`, full
   distribution metadata, optional PyPI publish.

2. **Installed, unpublished** — `python_source=true, is_package=false`: has
   `[build-system]` so it's importable with `uv`, but no readme/classifiers and no
   publish workflow.

3. **Tooling / tests only** — `python_source=false, has_python=true`: no `src/`,
   `package = false`, flat `tests/` + `conftest.py`. The dotfiles model.

4. **No Python** — `has_python=false`: no `pyproject.toml` at all; the version of record
   lives only in `.release-please-manifest.json` and tags.
:::

## Terraform

Gating question: [`include_terraform`](/copier-everything/questions/#include_terraform) bool — default
`false`.

Scaffolds a minimal Terraform workspace with syntax, style, and security checks layered on
top of `fmt`/`validate`.

### Generated files

| File | Purpose |
| --- | --- |
| `terraform/versions.tf` | Terraform version constraint block (no providers declared in the stub). |
| `terraform/variables.tf` | Placeholder variables block. |
| `terraform/outputs.tf` | Placeholder outputs block. |
| `terraform/main.tf` | Main resource block (empty stub). |
| `terraform/README.md` | Module README with SPDX header. |

### Hooks & CI steps

| Hook / step | Where | What it does |
| --- | --- | --- |
| `terraform_fmt` | prek gate | Auto-formats `.tf` files with `terraform fmt` (via `antonbabenko/pre-commit-terraform`). |
| `terraform_validate` | prek gate | Validates the configuration with `terraform validate`. Runs `terraform init -backend=false` automatically — offline while no providers are declared; add a provider and this becomes a network operation. |
| `terraform_tflint` | prek gate | Lints with tflint's bundled rules (offline; `tflint --init` is only needed for cloud plugins, which the stub ships none of). |
| `checkov` | prek gate (pip-backed) | Scans Terraform for IaC misconfigurations (e.g. a public bucket) that fmt/validate miss. Pip-backed — self-bootstraps, no system install. |
| `trivy` (IaC) | prek gate (mise) | Second IaC security scan layer via `trivy config --exit-code 1 --skip-check-update terraform`. No `--severity` filter (unlike the Dockerfile hook) — IaC misconfigs are the user's own resources where blocking even MEDIUM is worthwhile. |
| Set up Terraform (CI) | CI | `hashicorp/setup-terraform` with `terraform_wrapper: false` — the default output wrapper breaks `terraform_validate`'s JSON parsing. |
| Set up tflint (CI) | CI | `terraform-linters/setup-tflint` makes the tflint binary available to the prek gate. |

## Docker

Gating question: [`include_docker`](/copier-everything/questions/#include_docker) bool — default `false`.

A production-ready Dockerfile stub (non-root user, Python-aware) with two lint/security
layers: hadolint catches Dockerfile best-practice violations, trivy catches
misconfigurations, and a CI step builds the real image and scans its layers for CVEs.

### Generated files

| File | Purpose |
| --- | --- |
| `Dockerfile` | Multi-stage build stub. Both the Python (uv) and alpine branches create and drop to a **non-root user** so `trivy config` (DS-0002: running as root) passes out of the box. |
| `.dockerignore` | Excludes `.venv`, `.ty_cache`, `__pycache__`, and other noise from the build context. |
| `compose.yaml` | A minimal Compose file for local development. |

### Hooks & CI steps

| Hook / step | Where | What it does |
| --- | --- | --- |
| `hadolint` | prek gate (pip-backed) | The Dockerfile analog of shellcheck. `hadolint-py` is pip-backed so it self-bootstraps — no Docker or system install required. |
| `trivy-dockerfile` | prek gate (`mise x -- trivy`) | Scans the Dockerfile for misconfigurations: `trivy config --exit-code 1 --skip-check-update --severity HIGH,CRITICAL Dockerfile`. Runs offline (`--skip-check-update` uses bundled checks). LOW/MEDIUM advisories like "add a HEALTHCHECK" are app-specific and filtered out; remove `--severity` to surface them. Pinned in `mise.toml`. |
| Build image + scan for CVEs | CI only | `docker build -t <project_slug>:ci .` then `trivy image --exit-code 1 --ignore-unfixed --severity HIGH,CRITICAL <project_slug>:ci` (using the `trivy` installed from `mise.toml` via `jdx/mise-action`). Image-layer CVE scanning requires a built image, so it cannot be a local hook. `--ignore-unfixed` skips base-image CVEs with no available fix, keeping the gate actionable. |

## Helm

Gating question: [`include_helm`](/copier-everything/questions/#include_helm) bool — default `false`.

A starter Helm chart with local lint and CI manifest validation. Helm Go-templates are not
valid YAML, so `yamllint` automatically excludes `helm/*/templates/` when this module is on.

### Generated files

| File | Purpose |
| --- | --- |
| `helm/<project_slug>/.helmignore` | Standard Helm ignore patterns. |
| `helm/<project_slug>/Chart.yaml` | Chart metadata (name, version, description). |
| `helm/<project_slug>/values.yaml` | Default chart values. |
| `helm/<project_slug>/templates/_helpers.tpl` | Named template helpers. |
| `helm/<project_slug>/templates/deployment.yaml` | Deployment manifest stub. |
| `helm/<project_slug>/templates/service.yaml` | Service manifest stub. |

### Hooks & CI steps

| Hook / step | Where | What it does |
| --- | --- | --- |
| `helm-lint` | prek gate (`mise x -- helm`) | `helm lint helm/<project_slug>` — offline, triggers on any change under `helm/`. Pinned in `mise.toml`. |
| Validate rendered manifests | CI only | `helm template helm/<project_slug> \| kubeconform -strict -ignore-missing-schemas -summary` (using `helm` from `mise.toml` + SHA256-checksum-pinned `kubeconform`). Validates rendered manifests against upstream Kubernetes schemas (a network fetch, so CI-only). `-ignore-missing-schemas` skips CRDs/Custom Resources that have no upstream schema; `-strict` still rejects unknown fields on built-in kinds. |

:::tip[Bespoke Helm charts outside `include_helm`]
If your repo holds a Helm chart at a custom path without enabling `include_helm`,
uncomment the `ignore:` block in `.yamllint.yaml` and point it at your chart's templates
directory (for example `<chart-dir>/templates/`) so `yamllint` skips Go-template YAML.
:::

## SQL

Gating question: [`include_sql`](/copier-everything/questions/#include_sql) bool — default `false`.

Two follow-up questions are asked when `include_sql` is true:

- **`sql_dialect`** — the sqlfluff dialect (28 choices, default `sqlite`). Rendered into
  `sql/.sqlfluff`, which requires a dialect to function.
- **`sql_use_dbt`** — bool, default `false`. Sets `templater = dbt` in `.sqlfluff` and adds
  `sqlfluff-templater-dbt` to the hooks' `additional_dependencies` (required because the hook
  runs in an isolated pip venv where a system-level dbt install is not visible).

### Generated files

| File | Condition | Purpose |
| --- | --- | --- |
| `sql/.sqlfluff` | `include_sql` | sqlfluff configuration: dialect set from `sql_dialect`; templater set to `dbt` when `sql_use_dbt`. Carries a `#` SPDX header (verified by reuse) but excluded from hawkeye, which does not map that filename. |
| `sql/example.sql` | `include_sql` AND NOT `sql_use_dbt` | A simple annotated example query so sqlfluff is exercised on arrival. Omitted for the dbt shape — sqlfluff has nothing to lint until you add dbt models. |
| `sql/README.md` | `include_sql` | SQL directory README with basic usage notes. |

### Hooks

| Hook | Where | What it does |
| --- | --- | --- |
| `sqlfluff-fix` | prek gate (pip-backed) | Auto-fixes SQL style violations. Pip-backed — self-bootstraps, no system install. With `sql_use_dbt`: `additional_dependencies: ["sqlfluff-templater-dbt"]`. |
| `sqlfluff-lint` | prek gate (pip-backed) | Reports violations that could not be auto-fixed. Mirrors the ruff check+format pattern for SQL: fix first, then lint. With `sql_use_dbt`: `additional_dependencies: ["sqlfluff-templater-dbt"]`. |

:::note[dbt shape: no example.sql]
When `sql_use_dbt` is true, `sql/example.sql` is not generated. sqlfluff's dbt templater
needs a reachable dbt project and models to lint — without them it errors rather than
passes. The module is green-on-arrival without that file; add your dbt project structure
and models when you're ready.
:::

## Ansible

Gating question: [`contains_ansible`](/copier-everything/questions/#contains_ansible) bool — default `false`.

Ansible is a first-class cascade — orthogonal to Python and modelled in the same
`contains_ansible` pattern as `contains_python`. Both can coexist in the same repo. A
follow-up question selects the archetype:

- **`ansible_kind`** — str (`collection` | `role` | `playbooks`), asked when
  `contains_ansible` is true. Determines the directory layout, Galaxy metadata files, and
  whether Molecule is included.

:::note[Deliberately pyproject-free]
The Ansible toolchain carries no `pyproject.toml`. ansible-lint runs as an official prek
hook — no venv required. Molecule is invoked in CI via `uvx`-pinned commands. Both are
Renovate-bumped without a Python lockfile. YAML style is owned by the standalone
`yamllint` hook; ansible-lint defers its yaml rule to avoid duplication.
:::

### Generated files

| File | Condition | Purpose |
| --- | --- | --- |
| `ansible.cfg` | all kinds | Ansible config (roles path + defaults). Galaxy dependencies install to Ansible's default path, where `ansible-lint`, Molecule, and `ansible-playbook` all resolve them. |
| `requirements.yml` | all kinds | Declares Galaxy collection and role dependencies. Installed by CI before the prek gate runs. |
| `.ansible-lint` | all kinds | ansible-lint configuration (production profile, auto-discovered at the repo root). The yaml rule is disabled here — YAML style is owned by the standalone `yamllint` hook. |
| `galaxy.yml` | `collection` | Collection manifest (namespace, name, version, description). release-please bumps this file's `version` field. Publishable to Ansible Galaxy. |
| `meta/runtime.yml` | `collection` | Declares the minimum `requires_ansible` version. |
| `roles/example/` | `collection` | Starter role inside the collection (`tasks/main.yml`, `defaults/main.yml`). |
| `molecule/default/` | `collection`, `role` | Molecule scenario (`molecule.yml`, `converge.yml`, `verify.yml`). Not generated for `playbooks` — Molecule tests roles and collections, not playbooks. |
| `meta/main.yml` | `role` | Galaxy role metadata (`galaxy_info`: author, description, license, platforms). Publishable to Ansible Galaxy. |
| `meta/argument_specs.yml` | `role` | Formal argument spec for the role's entry point — enables `ansible-lint` argument validation. |
| `tasks/main.yml`, `defaults/main.yml`, `handlers/main.yml` | `role` | Standard role directory stubs. |
| `inventory/hosts.yml`, `inventory/group_vars/all.yml` | `playbooks` | Starter inventory and group variables. |
| `playbooks/site.yml` | `playbooks` | Main site playbook stub. The `playbooks` archetype is operational — it is not published to Galaxy and has no Molecule. |

### Hooks & CI steps

| Hook / step | Where | What it does |
| --- | --- | --- |
| `ansible-lint` | prek gate (official hook) | Lints all Ansible content at the `production` profile. The official hook runs in its own environment — no venv or pip extras required. Runs `--syntax-check` internally. Renovate bumps the pinned hook revision. |
| Install Galaxy content (CI) | CI | `ansible-galaxy install -r requirements.yml` (collections and roles) before the prek gate runs, so ansible-lint can resolve the collections and modules referenced in the content. |
| Molecule converge / idempotence / verify | CI — `collection` and `role` only | Runs the `molecule/default/` scenario via `uvx --with molecule-plugins[docker] molecule test` (converge, idempotence, then verify). Pinned via `uvx`; requires the Docker daemon (the CI runner provides it). Not run for the `playbooks` archetype. |
| Publish to Galaxy (`publish-galaxy.yml`) | CI — `collection` and `role` only | Fires on each GitHub Release. Publishes the built artifact to Ansible Galaxy. Requires the `ANSIBLE_GALAXY_API_KEY` repository secret — Galaxy has no OIDC equivalent, so a long-lived API key is unavoidable. |

:::note[Ansible template & licensing ergonomics]
On Ansible shapes, `licenserc.toml` excludes and `REUSE.toml` annotates `**/*.j2`,
`**/*.example`, `**/group_vars/**`, and `**/host_vars/**` so `hawkeye` + `reuse` work out
of the box without corrupting Jinja templates or extensionless inventory vars. The shell
and shebang hooks (`check-shebang-scripts-are-executable`, `shellcheck`, `shfmt`) also
set `exclude_types: [jinja]` so `.j2` templates that render to shell scripts aren't
rejected for missing `+x` or raw Jinja syntax.
:::

:::tip[VS Code integration]
The `redhat.ansible` extension is added to `.devcontainer/devcontainer.json` when both
`contains_ansible` and `include_devcontainer` are true. Outside the dev container, install
it manually to get YAML validation, hover docs, and task autocompletion inside playbooks,
roles, and collections.
:::

## Dev Container

Gating question: [`include_devcontainer`](/copier-everything/questions/#include_devcontainer) bool — default
`false`.

Governance and DX baseline files (`CODEOWNERS`, `SECURITY.md`, `CONTRIBUTING.md`, pull-request
template, issue forms) are **always on**. The dev container is the one opinionated,
heavier-weight DX piece — it pulls a container image — so it is opt-in.

### Generated files

| File | Purpose |
| --- | --- |
| `.devcontainer/devcontainer.json` | VS Code / GitHub Codespaces dev container definition. Strict JSON (no comments) so `check-json` passes; covered by the existing `**/*.json` REUSE annotation. |

### Behavior by shape

Every shape includes the `ghcr.io/devcontainers-extra/features/mise:1` feature so `mise` is
available inside the container and runs `mise trust mise.toml && mise install && mise run setup`
in `postCreateCommand`.

| Setting | Python (`has_python`) | Ansible-only (`has_ansible`) | Non-Python / non-Ansible |
| --- | --- | --- | --- |
| `image` | `mcr.microsoft.com/devcontainers/python:<python_version>` | `mcr.microsoft.com/devcontainers/python:<python_version>` | `mcr.microsoft.com/devcontainers/base:debian` |
| `postCreateCommand` | `mise trust mise.toml && mise install && mise run setup` (+ Galaxy install if `has_ansible`) | `mise trust mise.toml && mise install && mise run setup && mise x -- uv tool install ansible-lint && mise x -- uvx --from ansible-core ansible-galaxy install -r requirements.yml` | `mise trust mise.toml && mise install && mise run setup` |
| VS Code `python.defaultInterpreterPath` | `.venv/bin/python` | — | — |
| VS Code extensions | `charliermarsh.ruff`, `tamasfe.even-better-toml` (+ `redhat.ansible` if `has_ansible`) | `charliermarsh.ruff`, `tamasfe.even-better-toml`, `redhat.ansible` | `charliermarsh.ruff`, `tamasfe.even-better-toml` |

:::tip[Codespaces support]
The `devcontainer.json` is compatible with GitHub Codespaces out of the box. Open the
repo in Codespaces and the Python environment (if applicable) is ready after the
`postCreateCommand` runs.
:::

## Docs Site

Gating question: [`include_docs_site`](/copier-everything/questions/#include_docs_site) bool — default
`true`.

Unlike every module above, this one is **opt-out**: every repo descended from this template
is meant to eventually carry a docs site, so the default flips the other way round. Set it to
`false` to skip it entirely.

This scaffolds the *mechanism* only — an isolated Astro Starlight + Bun project under `docs/`
with the shared Terminal Slate accent palette, a starter landing page and `404.md`, `mise.toml`
`docs:*` tasks, and a GitHub Pages workflow that runs `bun run build` on PRs and deploys on
`main`. Real navigation and content are authored per repo, not by Copier.

### Generated files

| File | Purpose |
| --- | --- |
| `docs/package.json` | Private ES module pinning `astro`, `@astrojs/starlight`, and `sharp`, with `dev`, `build`, and `preview` scripts. `copier copy --trust` runs `bun install --cwd docs` to generate `docs/bun.lock`. |
| `docs/bunfig.toml` | Sets `minimumReleaseAge = 86400` (1 day) matching `pyproject.toml`'s `exclude-newer`. |
| `docs/astro.config.mjs` | Starlight config: `site` (`https://<repo_owner>.github.io`), `base` (`/<repo_name>`), Terminal Slate favicon/logo, GitHub social link (Starlight 0.43+ array syntax), `editLink`, `lastUpdated: true`, and `./src/styles/custom.css`. |
| `docs/tsconfig.json` | Strict Astro TypeScript config (`astro/tsconfigs/strict`). |
| `docs/src/content.config.ts` | Starlight content-collection loader (`docsLoader()` + `docsSchema()`). |
| `docs/src/styles/custom.css` | Terminal Slate accent palette (`#388bfd` / `#79c0ff`) and table inline-code nowrap rule. |
| `docs/public/favicon.svg` & `docs/src/assets/logo.svg` | The `>` prompt-glyph mark used as both favicon and header logo. |
| `docs/src/content/docs/index.mdx` | Starter `splash` landing page — replace with real repo docs and preview with `mise run docs:dev`. |
| `docs/src/content/docs/404.md` | Custom Starlight `404` page linking back to `/<repo_name>/`. |
| `.github/workflows/docs.yml` | Thin caller to `nivintw/repo-management`'s `reusable-docs.yml` (`mise` + `bun` under `docs/`): verifies `bun install --frozen-lockfile && bun --bun run build` on PRs and deploys `docs/dist/` to GitHub Pages on `main` and `workflow_dispatch`. |

:::note[Also touches `rumdl.toml`, `mise.toml`, `licenserc.toml`, `REUSE.toml`, and `typos.toml`]
With `include_docs_site` on:

- `mise.toml` pins `bun`, sets `ASTRO_TELEMETRY_DISABLED = "1"`, runs `bun install --cwd docs --frozen-lockfile` in `setup`, and defines `docs:dev`, `docs:build`, and `docs:preview`.
- `rumdl.toml` disables `MD033` (MDX components / inline HTML), excludes `docs/node_modules/**` and `docs/dist/**`, and ignores `MD041` under `docs/src/content/docs/**/*.{md,mdx}` (Starlight renders frontmatter `title` as `<h1>`). `[MD046]` enforces fenced code blocks.
- `licenserc.toml` + `REUSE.toml` license `docs/bun.lock`, `docs/public/**`, `docs/src/assets/**`, and frontmatter-first `docs/src/content/docs/**` via `REUSE.toml`.
- `typos.toml` excludes `docs/bun.lock`.
:::

:::tip[Part of a fleet-wide rollout]
This module implements the fleet-wide Starlight + Bun docs stack isolated under `docs/` (see
[repo-management#157](https://github.com/nivintw/repo-management/issues/157)). Keeping JS/TS
files under `docs/` keeps the repo root clean and avoids `src/` collisions with Python repos.
:::
