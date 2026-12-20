<!--
SPDX-FileCopyrightText: © 2026 Tyler Nivin
SPDX-License-Identifier: MIT
-->

# Agent instructions — copier-everything

This is a [Copier](https://copier.readthedocs.io) **project template**, not an application.
Almost everything here is *template source* that renders into a generated project. Read this
before editing.

## AI disclosure and authorship

Be transparent about AI assistance without claiming authorship — humans bear legal and
operational accountability for the code, and AI cannot:

- **External actions (issues, PRs, comments, reviews):** Always identify yourself as an AI
  assistant acting on the user's behalf.
- **No AI authorship:** Do not add `Co-Authored-By:` or `Signed-off-by:` trailers for AI,
  alter git author/committer metadata, or add AI names to copyright/SPDX headers.
- **Disclosing assisted code:** Disclose AI assistance in the PR description rather than
  repeating boilerplate on every commit. If noted in commit history at all, use an
  informational `Assisted-By:` trailer only on substantive commits.

## The one rule that matters most

**Edit the `.jinja` source under `template/`, never rendered output.** Files in `template/`
end in `.jinja` and contain Jinja2 placeholders (`{{ project_slug }}`) and logic
(`{% if has_python %}`). A generated project is the *output* of rendering them — changing a
rendered file fixes nothing here. If you catch yourself editing a file with no `.jinja`
suffix inside a generated tree, stop: the fix belongs in the corresponding `template/….jinja`.

## Layout

- **`copier.yml`** — the questions (the template's whole interface) plus `_tasks` (post-copy
  setup) and `_exclude`. Add a question here before consuming its answer in `template/`.
- **`template/`** — the rendered tree. `_subdirectory: template`, `.jinja` suffix stripped on
  render.
- **`mise.toml`** — pinned repo-level CLIs (`uv`, `prek`, `hawkeye`, `taplo`, `helm`) and
  project tasks (`setup`, `test`, `matrix`, `gate`, `check`). Python itself stays `uv`-managed
  via `.python-version` + `pyproject.toml`.
- **`tests/`** — `render-matrix.sh` (the matrix test suite), `answers/*.yml` (one answer set
  per shape), and the pytest suite (`uv run pytest` / `mise run test`).
- **Repo-root tool configs** — `licenserc.toml`, `lychee.toml`, `rumdl.toml`, `typos.toml`,
  `.yamllint.yaml`, `release-please-config.json`, `.release-please-manifest.json` (and their
  `template/*.jinja` counterparts).

### Conditional-path filename convention

A path segment can itself be a Jinja conditional, so a whole file/dir renders only when an
answer is set. The empty-string result drops it:

```text
template/{% if include_docker %}Dockerfile{% endif %}.jinja      # only when include_docker
template/{% if has_python %}.python-version{% endif %}.jinja     # only for Python projects
```

When the condition is false the name collapses to empty and Copier emits nothing. Use this
(not in-file `{% if %}` around the whole body) to gate an entire file's existence.

### The Python shape levers

Three decoupled answers, not one: `has_python` (hidden, computed — Python present for any
reason) → `python_source` (is there a `src/<pkg>`) → `is_package` (built as an installable
dist). Gate Python config on `has_python`; gate source/`__init__.py` on `python_source`;
gate build-system/dist metadata and publish on `is_package`. Don't conflate them.

## Quality gate, render & test

```console
mise run gate      # prek hooks on this repo's own files (same task CI runs)
mise run test      # pytest suite (sync checks, validators, workflow/hook tests)
mise run check     # test + gate
mise run matrix    # render every tests/answers/*.yml shape + run full gate on each
copier copy --defaults --data-file tests/answers/pkg.yml --skip-tasks . /tmp/out   # one shape
```

Adding a new shape = a new `tests/answers/<name>.yml`. Changing template behavior in a way
that needs coverage = add or adjust an answer set so a shape exercises it.

## Licensing — REUSE / SPDX

Files carry SPDX headers (REUSE-compliant). `hawkeye` (`licenserc.toml`, run as part of
`mise run gate` and on commit) inserts and formats headers automatically on this repo's own
files, and `reuse` verifies overall compliance:

- **`template/**`** is covered by `REUSE.toml`'s `precedence = "override"` — its `.jinja`
  headers hold `{{ license }}` placeholders that only resolve at render time, so `reuse` must
  not parse them. The *rendered* headers are verified per-shape by `mise run matrix`.
- Only files that can't carry inline comments (JSON, lockfiles, frontmatter-first agent defs,
  SVG assets) need an annotation in `REUSE.toml` (and an exclude in `licenserc.toml`).

## Release flow

`release-please` (manifest mode, in `.github/workflows/main.yml`) maintains a Release PR off
Conventional Commits, bumps the version + `CHANGELOG.md`, and cuts the tag/Release. Use
**Conventional Commit** messages (`feat:`, `fix:`, `chore:`…) — they drive versioning. The
generated project gets its own equivalent flow under `template/.github/workflows/`.

## Before you call it done

Run `mise run check` and `mise run matrix` (or at least the shapes your change touches) and
confirm they're green. A change that renders a broken project is not done, even if this repo's
own files look fine.
