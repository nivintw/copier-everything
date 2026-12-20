#!/usr/bin/env bash
# SPDX-FileCopyrightText: © 2026 Tyler Nivin
# SPDX-License-Identifier: MIT

# Render every answer set in tests/answers/ and run the full quality gate on each
# generated project. Which checks run is derived from what the render produced (a
# pyproject → uv/ruff/ty/pytest; *.bats → bats), so adding a new shape is just a new
# answers file. This is copier-everything's own test suite — run locally or in CI.
#
#   Run:  tests/render-matrix.sh
#
# Shapes are independent, so they run in PARALLEL: the orchestrator renders + gates one
# shape (full-modules, which enables every module) first to warm the shared prek/uv caches,
# then fans the rest out via `xargs -P` (cap = CPU count). Each shape re-invokes this script
# in single-shape mode (`--one`) as its own process — no bash-4 job control needed (macOS
# ships bash 3.2). Per-shape output is buffered to a log and printed grouped at the end.
#
# Requires: mise, copier, uv (provides uvx), reuse, bats, git, rsync, terraform, tflint
# (the last two back the full-modules shape's terraform hooks). Release-binary hook tools
# (hawkeye, taplo, osv-scanner, trivy, helm, prek, uv) are pinned in each rendered project's
# mise.toml and installed by mise during cache warmup.
set -uo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ANSWERS_DIR="$REPO_ROOT/tests/answers"

# ----------------------------------------------------------------------------------------
# Single-shape mode: `render-matrix.sh --one <answers> <src> <work>`. Renders + gates ONE
# shape, appending formatted results to <work>/logs/<name>.log and touching
# <work>/fail/<name> if any check fails. Invoked by the orchestrator (below), never by hand.
# ----------------------------------------------------------------------------------------
if [ "${1:-}" = "--one" ]; then
  answers="$2"
  SRC="$3"
  WORK="$4"
  name="$(basename "$answers" .yml)"
  out="$WORK/render/$name"
  log="$WORK/logs/$name.log"

  # A shape leaves a "done" marker ONLY when it reaches a known conclusion — the success
  # path's end or fail_exit. Deliberately NOT a `trap … EXIT`: that would also fire on an
  # abnormal exit (a `set -u` unbound-var error mid-run), masking it as completed. So any
  # path that doesn't reach a done() call — a SIGKILL (OOM), a `set -u` abort, or xargs
  # failing to exec the worker — leaves no marker and is caught as a failure downstream.
  done_mark() { touch "$WORK/done/$name"; }

  emit() { printf '%s\n' "$*" >>"$log"; } # append a line to this shape's log
  mark_fail() { touch "$WORK/fail/$name"; }
  fail_exit() { # label, [logfile-to-tail]
    emit "    ❌ $1"
    [ -n "${2:-}" ] && sed 's/^/        /' "$2" | tail -15 >>"$log"
    mark_fail
    done_mark
    exit 0
  }
  run() { # label, cmd...
    local label="$1"
    shift
    local cmdlog
    cmdlog="$(mktemp "$WORK/tmp.XXXXXX")"
    if (cd "$out" && "$@" >"$cmdlog" 2>&1); then
      emit "    ✅ $label"
    else
      emit "    ❌ $label"
      sed 's/^/        /' "$cmdlog" | tail -15 >>"$log"
      mark_fail
    fi
    rm -f "$cmdlog"
  }

  emit "═══ shape: $name ═══"

  rlog="$(mktemp "$WORK/tmp.XXXXXX")"
  copier copy --defaults --data-file "$answers" --skip-tasks "$SRC" "$out" >"$rlog" 2>&1 ||
    fail_exit "render FAILED" "$rlog"
  (cd "$out" && git init -q && git add -A) >"$rlog" 2>&1 ||
    fail_exit "git init/add FAILED" "$rlog"
  rm -f "$rlog"
  # Guard against a vacuous pass: the gate (prek/reuse) runs on tracked files, so
  # an empty index would let every check "pass" having inspected nothing.
  [ -n "$(cd "$out" && git diff --cached --name-only)" ] ||
    fail_exit "nothing staged — render/staging produced no files"

  # Trust is handled via MISE_TRUSTED_CONFIG_PATHS="$WORK/render" exported by the
  # orchestrator (no persistent trust entries leaked into ~/.local/state/mise). On the warmup
  # shape (full-modules, which enables every module's tools), run `mise install` to ensure
  # every pinned CLI is present before the parallel fan-out; if that fails, bail out early so
  # the marker lets the orchestrator avoid racing 18 workers against an unpopulated mise store.
  if [ "${RENDER_MATRIX_WARMUP:-0}" = "1" ]; then
    run "mise install" mise install
    if [ ! -f "$WORK/fail/$name" ]; then
      touch "$WORK/mise-warmed"
    fi
  fi

  # For Python shapes, materialize uv.lock the way a real generated repo does (its `_tasks`
  # run `uv sync` before the first commit) and stage it, so the gate runs against a realistic
  # tree. In particular the osv-scanner hook keys off a committed uv.lock.
  if [ -f "$out/pyproject.toml" ]; then
    run "uv lock" uv lock
    run "stage uv.lock" git add -A
  fi

  # For Starlight docs shapes, materialize docs/bun.lock (mirroring `_tasks` running
  # `bun install --cwd docs`) and stage it so reuse/typos/prek see a realistic tree.
  # On the warmup shape (full-modules), run a full install + `mise run docs:build` to prove
  # the rendered Starlight site compiles cleanly and warm Bun's package cache.
  if [ -f "$out/docs/package.json" ]; then
    if [ "${RENDER_MATRIX_WARMUP:-0}" = "1" ]; then
      run "bun install (docs)" mise x -- bun install --cwd docs
      run "stage docs/bun.lock" git add -A
      run "docs:build (Starlight)" mise run docs:build
    else
      run "bun lock (docs)" mise x -- bun install --cwd docs --lockfile-only
      run "stage docs/bun.lock" git add -A
    fi
  fi

  # Always: licensing. (hawkeye + taplo run inside prek below: a fixer hook that changes a
  # file fails the run, so the rendered tree must already be headered and formatted.)
  run "reuse lint" reuse lint
  run "prek (all hooks)" env SKIP=no-commit-to-branch mise run gate

  # Python checks, only if the render produced a pyproject.
  if [ -f "$out/pyproject.toml" ]; then
    run "uv sync" uv sync
    run "ruff check" uv run ruff check .
    run "ruff format --check" uv run ruff format --check .
    run "ty check" uv run ty check .
    run "validate-pyproject" uvx validate-pyproject pyproject.toml
    if compgen -G "$out/tests/test_*.py" >/dev/null; then
      run "pytest" uv run pytest -q
    fi
  fi

  # bats, only if the render produced shell tests.
  if compgen -G "$out/tests/*.bats" >/dev/null; then
    run "bats tests/" bats tests/
  fi

  done_mark # reached the end cleanly (failures, if any, are recorded as fail-markers)
  exit 0
fi

# ----------------------------------------------------------------------------------------
# Orchestrator mode.
# ----------------------------------------------------------------------------------------
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT
mkdir -p "$WORK/logs" "$WORK/fail" "$WORK/render" "$WORK/done"
# Trust every ephemeral render tree via env var instead of calling `mise trust` per worker,
# avoiding both concurrent writes to ~/.local/state/mise and leaking dead temp paths there.
export MISE_TRUSTED_CONFIG_PATHS="$WORK/render${MISE_TRUSTED_CONFIG_PATHS:+:$MISE_TRUSTED_CONFIG_PATHS}"

# Render from a .git-less copy so the WORKING TREE is what gets tested (Copier would
# otherwise render the last commit of a git source, hiding uncommitted changes).
SRC="$WORK/src"
rsync -a --exclude '.git' --exclude '.venv' --exclude 'docs/node_modules' --exclude 'docs/dist' --exclude 'docs/.astro' "$REPO_ROOT/" "$SRC/"

missing=()
for tool in mise copier uv uvx reuse bats git rsync terraform tflint; do
  command -v "$tool" >/dev/null 2>&1 || missing+=("$tool")
done
if [ "${#missing[@]}" -gt 0 ]; then
  echo "ERROR: missing required tools: ${missing[*]}" >&2
  exit 1
fi

shopt -s nullglob
shapes=("$ANSWERS_DIR"/*.yml)
if [ "${#shapes[@]}" -eq 0 ]; then
  echo "ERROR: no answer sets found in $ANSWERS_DIR" >&2
  exit 1
fi

# Tripwire for the cache-warming invariant below: it's safe only because exactly one shape
# sets sql_use_dbt:true. A second one would silently reintroduce the parallel-bootstrap race
# the comment below describes — fail loudly here instead of letting it happen unnoticed.
# No 2>/dev/null: every path in $shapes is a just-globbed, guaranteed-existing file, so a grep
# error here is a real I/O problem worth seeing, not expected noise. grep runs alone (no pipe)
# so its exit status reaches $? directly — PIPESTATUS doesn't survive a $(...) substitution.
sql_dbt_matches="$(grep -l '^sql_use_dbt: *true' "${shapes[@]}")"
grep_status=$?
if [ "$grep_status" -gt 1 ]; then
  echo "ERROR: grep failed (exit ${grep_status}) while scanning $ANSWERS_DIR for sql_use_dbt fixtures" >&2
  exit 1
fi
sql_dbt_shapes=0
[ -n "$sql_dbt_matches" ] && sql_dbt_shapes=$(wc -l <<<"$sql_dbt_matches")
if [ "$sql_dbt_shapes" -gt 1 ]; then
  echo "ERROR: ${sql_dbt_shapes} fixtures set sql_use_dbt: true, but the cache-warming step" >&2
  echo "  below only warms ONE dbt-templater hook env. Warm an additional shape too, or the" >&2
  echo "  unwarmed shapes race to bootstrap the same env concurrently." >&2
  exit 1
fi

# Warm the shared caches with one shape BEFORE fanning out, so the parallel workers don't
# each cold-bootstrap the same prek/uv hook envs at once. full-modules enables every module,
# so it pulls the superset of hook environments; fall back to the first shape if it's gone.
#
# INVARIANT this relies on: no two shapes share a hook env that full-modules does NOT warm.
# Today the only un-warmed env is sqlfluff's dbt-templater variant (full-modules sets
# sql_use_dbt:false), needed by exactly one shape (sql-dbt) — so it bootstraps alone, no
# race. The tripwire above catches a second sql_use_dbt:true shape; if you add one, warm that
# variant too (or accept relying on prek's install-time locking for the concurrent bootstrap).
warm="$ANSWERS_DIR/full-modules.yml"
[ -f "$warm" ] || warm="${shapes[0]}"
RENDER_MATRIX_WARMUP=1 "$0" --one "$warm" "$SRC" "$WORK" || true

# Fan the remaining shapes out across CPUs — but only if the warmup installed mise tools
# cleanly (otherwise all parallel workers would race to install the same tools concurrently).
if [ -f "$WORK/mise-warmed" ]; then
  rest=()
  for s in "${shapes[@]}"; do
    [ "$(basename "$s")" = "$(basename "$warm")" ] && continue
    rest+=("$s")
  done
  if [ "${#rest[@]}" -gt 0 ]; then
    jobs="$(getconf _NPROCESSORS_ONLN 2>/dev/null || echo 4)"
    printf '%s\0' "${rest[@]}" |
      xargs -0 -P "$jobs" -I {} "$0" --one {} "$SRC" "$WORK"
  fi
fi

# Positive completion check: every shape must have left a done-marker. A missing one means
# its worker never finished (SIGKILL/OOM, or xargs failed to exec it) — treat that as a
# failure so a dead worker can't pass for green by simply leaving no fail-marker.
for s in "${shapes[@]}"; do
  n="$(basename "$s" .yml)"
  if [ ! -f "$WORK/done/$n" ]; then
    printf '═══ shape: %s ═══\n    ❌ did not complete (worker killed, or never ran)\n' "$n" >>"$WORK/logs/$n.log"
    touch "$WORK/fail/$n"
  fi
done

# Print every shape's buffered output, grouped, in a stable (alphabetical) order.
for log in "$WORK"/logs/*.log; do
  cat "$log"
done

echo "═══════════════════════════════"
# Exit status is a plain pass/fail driven by the fail markers (one per failed shape; a raw
# count could wrap to 0 mod 256 and turn a mass failure green).
fail_count=$(find "$WORK/fail" -type f | wc -l | tr -d ' ')
if [ "$fail_count" -eq 0 ]; then
  echo "ALL SHAPES GREEN ✅"
  exit 0
fi
echo "FAILURES: $fail_count shape(s) failed ❌"
exit 1
