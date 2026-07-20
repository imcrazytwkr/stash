# Test Plan for `stash`

A focused test plan for `stash`, a single-purpose reimplementation of GNU
Stow that links dotfiles from a source "stash" directory into a target
directory (default `$HOME`) via **relative symlinks**, tracking state in a
JSON **lockfile**.

The plan is modelled on the GNU Stow test suite (`t/*.t`, Perl/Test::More)
and adapted to `stash`'s architecture. Per the README, several Stow features
are intentionally **not** implemented; tests for those are omitted (see
[Out of scope](#out-of-scope-omitted-stow-features)).

---

## 0. Current state of the code (read before writing tests)

> :warning: The app currently fails to import and several modules have
> latent `NameError`s. The tests below are written against the **intended**
> behaviour (as described in the README and the docstrings), not the current
> broken behaviour. Many of them will fail until the bugs are fixed, which is
> the point — they double as regression goals (see [AGENTS.md §4:
> Goal-Driven Execution](AGENTS.md)).

Known blockers discovered while reading the source (tests will surface these;
list is **not** exhaustive, do not trust it blindly):

| File | Problem |
| --- | --- |
| `lib/paths.py` | `Union` used in `PathParts = Union[...]` but not imported → `NameError` at import time. Blocks the whole app. |
| `providers/__init__.py` | `__all__[...]` missing `=` → `NameError` (subscript of undefined name). |
| `providers/planned_files.py` | `defaultdict(prefix)` — `defaultdict` not imported, `prefix` undefined; `iterate_files` not imported; calls `is_symlink_outside` (should be `is_symlink_target_outside`). |
| `providers/existing_files.py` | `iterate_files` not imported; `self.existing_files.append(...)` should be the local `existing_files`; `resolve_symlink(dirpath, ...)` likely meant `filepath`. |
| `providers/lockfile.py` | `logging` used but not imported; `module_path` undefined in `is_valid_node` (meant `module`); `err_invalid_modules` references `outside_links` (meant `invalid_modules`). |
| `actions/prepare.py` | `existing` used where `existing_node` was meant; `conflicts_count` incremented but `conflict_count` was the variable declared. |
| `actions/apply.py` | `logger.info("Target %s already points to %s, skipping")` — no format args; `remove_nodes` looks up each node in the very dict it is iterating, so the `linked == node` comparison is effectively always-true (logic bug). |
| `actions/reverse.py` | `LinkType` referenced in `log_deletions` but not imported. |
| `models/config.py` | `normalize_to_path`: `return Path.resolve()` (unbound) — should be `raw.resolve()`. |
| `models/node_ref.py` | Overrides `NamedTuple.__new__` as `@classmethod`; worth a dedicated equality/construction test. |

**Prerequisite milestone:** a smoke test `import stash` must pass before
anything in §3/§4 can run. Add it as the very first test.

---

## 1. Testing framework & layout

- **Framework:** Python stdlib `unittest` (the README stresses *no external
  dependencies*; `black` is already the only dev tool via `Makefile`).
  Write tests so they are also runnable under `pytest` with no changes
  (plain `unittest.TestCase`, no pytest-only constructs).
- **No network, no `$HOME` mutation.** Every test builds its own throwaway
  source + target tree under `tempfile.TemporaryDirectory()` and passes
  explicit `-s`/`-t`/`-l` paths. Never rely on the real `$HOME`.
- **Helpers** (one small module, see §2): create files/dirs, assert a path is
  a relative symlink to a specific target, assert a path does not exist, dump
  a lockfile, etc. — the moral equivalent of Stow's `make_link` /
  `check_link` / `check_dir` / `check_no_link`.
- **Entrypoint:** tests exercise `stash.main(argv)` end-to-end (the public
  surface) for §3, and import classes directly for the unit-level §4.
- **Proposed layout:**

  ```
  tests/
    __init__.py
    helpers.py            # temp-tree builders + symlink/dir assertions
    conftest_stub.py      # optional, documented only
    test_smoke.py         # import + CLI -h
    test_args.py          # argparse / Config normalisation (§3.1)
    test_apply.py         # APPLY / "stow" scenarios (§3.2)
    test_reverse.py       # REVERSE / "unstow" scenarios (§3.3)
    test_folding.py       # automatic fold/unfold (§3.4)
    test_conflicts.py     # ExistingFilePolicy (§3.5)
    test_lockfile.py      # lockfile round-trip & validation (§3.6)
    test_paths.py         # paths edge cases: spaces, relative, escaping symlinks (§3.7)
    unit/
      test_file_node.py   # trie insert/find/squash (§4.1)
      test_path_map.py    # PathMap / LockFile dict semantics (§4.2)
      test_node_ref.py    # NodeRef construction/equality (§4.3)
      test_config.py      # Config normalisation (§4.4)
  ```

- **Makefile target to add:** `test: ; python3 -m unittest discover -s tests`
  (and `format` already lints). Keep it dependency-free.

---

## 2. Shared test helpers (`tests/helpers.py`)

A small toolkit so scenario tests read like Stow's. Suggested API:

- `make_source(root, module, *relpath)` — create `root/source/module/<relpath>` (dirs as needed), return it.
- `write(path, text="")` — create a file with content.
- `run_stash(argv, cwd=None)` — call `stash.main(argv)`; return `(rc, captured_logs)`.
- `read_lockfile(path)` / `write_lockfile(path, obj)` — JSON helpers.
- Assertions:
  - `assertIsRelSymlink(case, link, expected_target)` — `link.is_symlink()` is true, `os.readlink` is **relative** (`not os.path.isabs`), and `link.resolve() == expected_target`.
  - `assertNotLinked(case, path)` — path is absent or a real file/dir (not a symlink into the stash).
  - `assertTreeMatches(case, root, expected_paths)` — exact set of files/symlinks under `root`.
- A `StashEnv` context manager that creates `source/`, `target/`, `Linkfile.lock` paths and tears down on exit.

---

## 3. Scenario tests (black-box, via `stash.main`)

Each item: **name → setup → action → verify**. "Stow" = `stash -A`, "unstow"
= `stash -R`. All relative symlinks are verified to actually be *relative*.

### 3.1 Argument parsing & config (`test_args.py`, `unit/test_config.py`)

Mirrors Stow `t/cli.t` / `t/cli_options.t`.

1. `stash -h` prints usage and exits 0.
2. Action group is mutually exclusive: `-A -P` / `-P -R` → argparse error, nonzero exit.
3. At least one module required (nargs="+"): no modules → argparse error.
4. `-A` → `Action.APPLY`; `-P` → `Action.PREPARE`; `-R` → `Action.REVERSE`.
5. `-An` (dry-run) collapses to `PREPARE` (documented equivalence: "`-P` … same as `-An`").
6. `-v` / `--verbose` raises logging level; verbosity clamps at `MAX_VERBOSITY = 2`; negative rejected.
7. `--existing` accepts only `ERROR|KEEP|OVERWRITE`; unknown value → argparse error.
8. `-s`/`--source` non-dir or missing → `Config` raises (TypeError per source).
9. `-t`/`--target` non-dir or missing → `Config` raises.
10. Named module that is not a directory under source → `ValueError`.
11. Duplicate module names on the CLI are de-duplicated.
12. `-l`/`--lockfile` overrides default `Linkfile.lock`; default lockfile location is inside source dir.

### 3.2 APPLY — "stow" (`test_apply.py`)

Mirrors Stow `t/stow.t`.

1. **Single flat file.** module `m1` with `file1`; `stash -A m1` → `target/file1` is a relative symlink → `source/m1/file1`; lockfile lists `m1`.
2. **Nested directories.** module `m1` with `d1/d2/file`; `stash -A m1` → leaf linked, parent dirs created as real dirs in target.
3. **Idempotent re-apply.** run `-A m1` twice → second run reports "nothing has been done", no changes, lockfile unchanged.
4. **Two independent modules** applied together (`-A m1 m2`) → both linked; lockfile has both modules.
5. **Apply into a pre-existing real target dir** (the "unfold on install" case): target already contains a real dir `d1`; module provides `d1/file` → `d1` stays a real dir, `d1/file` becomes a symlink.
6. **All symlinks are relative** (never absolute) — assert via `os.readlink` across all scenarios (this is a stated invariant in the README).

### 3.3 REVERSE — "unstow" (`test_reverse.py`)

Mirrors Stow `t/unstow.t`.

1. **Full reverse.** apply `m1`, then `stash -R m1` → all of `m1`'s links removed; lockfile no longer lists `m1`; if it was the only module, lockfile file is deleted.
2. **Reverse one of several.** apply `m1 m2`, then `-R m1` → only `m1`'s links go; `m2`'s links untouched; lockfile still lists `m2`.
3. **Reverse not-applied module.** `stash -R m1` when `m1` was never applied → warning logged, exit without error, nothing removed.
4. **Dry-run reverse.** `stash -Rn m1` logs the planned deletions, makes no FS changes, does not rewrite lockfile.
5. **Reverse is also idempotent** (reversing twice = no-op second time).
6. (Behavior to confirm against code, then pin in a test) **empty parent cleanup:** after reversing all leaves inside a folded dir, verify whether stale empty dirs are removed or left; write the test to match intended behaviour (cleanup expected, matching Stow).

### 3.4 Automatic folding (`test_folding.py`)

Mirrors Stow `t/foldable.t`. Folding is automatic and non-configurable in `stash`.

1. **Fold a fully-owned subtree.** module `m1` owns every leaf under `d1/` → after apply, `target/d1` itself is one relative symlink → `source/m1/d1` (not individual leaf links).
2. **No fold when shared.** `m1` and `m2` each contribute a different leaf under `d1/` → `d1` stays a real dir with two leaf symlinks.
3. **Unfold on second module.** apply `m1` (folds `d1`); then apply `m2` adding `d1/other` → `d1` becomes a real dir, `m1`'s leaves and `m2`'s leaf are individual symlinks.
4. **Refold after reverse.** from the shared state in (3), `-R m2` → `d1` re-folds back to a single symlink owned by `m1`.
5. **Mixed leaf/dir under same parent is not folded** when a child is a real file rather than a link.

### 3.5 Conflicts & existing-file policy (`test_conflicts.py`)

Mirrors Stow `t/conflicts.t`; uses `--existing`/`--existing-file-policy`.

1. **ERROR (default) vs real file.** target already has a real (non-managed) file where a module wants to link → `-A` raises `ValueError` ("Detected N conflicts …"), no links created, lockfile untouched.
2. **KEEP.** same setup + `--existing KEEP` → existing file is preserved (verified not a symlink), module does not link over it; apply otherwise succeeds.
3. **OVERWRITE.** same setup + `--existing OVERWRITE` → existing file is removed and replaced by the relative symlink.
4. **Managed symlink reassignment.** target already has a symlink managed by module `m1`; apply `m2` claiming the same path → ownership moves to `m2` (link target updated), no error.
5. **Duplicate file across modules.** two modules both contain identical relative path `d1/f` → `PlannedFilesCollector` raises ("N files are present in multiple modules"); verify the error and that nothing is linked.
6. **Conflict reporting** lists every offending path (ERROR path logs the full set before raising) — assert the log lines.

### 3.6 Lockfile (`test_lockfile.py`)

No Stow equivalent; this is `stash`-specific.

1. **Round-trip.** `apply` writes a lockfile; a fresh `prepare` reads it back and computes the same target state (no diffs logged).
2. **Module missing on disk.** lockfile references module `ghost` that no longer exists under source → `get(strict=True)` raises; non-strict path warns and drops it.
3. **All-reversed → file removed.** reverse the last module → lockfile file is unlinked (not left empty).
4. **Invalid node in lockfile.** lockfile lists a path whose source isn't a file/dir/symlink as claimed, or whose target isn't a symlink, or whose symlink escapes the module → counted as an error, `get` raises after parsing.
5. **Symlink escaping module** (source symlink points outside its module) → rejected by validation.
6. **Deterministic serialization:** `put` writes sorted keys + sorted entries (assert byte-stable ordering on a fixed input), matching the `json.dump(..., sort_keys=True, indent=2)` in the provider.

### 3.7 Paths & symlink edge cases (`test_paths.py`)

Mirrors Stow `t/spaced_paths.t` and relative-path guarantees.

1. **Spaces in names.** module + target paths containing spaces (e.g. `my module/My Config.conf`) → linked correctly; reverse removes correctly.
2. **Relative-only invariant.** across all scenarios, every created link's `readlink` is relative (no leading `/`).
3. **Symlink inside module pointing inside the same module** → allowed and linked.
4. **Symlink inside module escaping the module** → `PlannedFilesCollector` warns (non-strict) / raises (strict) and skips it; it is *not* linked.
5. **Deeply nested** structure (≥4 levels) folds/unfolds correctly.
6. **Unicode filenames** → handled (lockfile written with `ensure_ascii=False`).

---

## 4. Unit tests (white-box)

Small, fast, no filesystem where avoidable.

### 4.1 `lib/file_node.py` (`unit/test_file_node.py`)

- `get_common_prefix_length` for: identical, prefix-of, disjoint, empty.
- `FileNode.create_root().insert(...)` for: simple insert, insert child of a SYMLINK node raises `PrefixError`, insert node that splits an existing edge, insert node that is a prefix of an existing edge (DIR only).
- `find`: hit, miss, partial.
- `can_squash` / `squash`:
  - leaf dir → False.
  - dir whose every child is a symlink to module `m` → True; `squash()` collapses it to a single symlink owned by `m`.
  - dir whose children are symlinks to *different* modules → False.
  - dir mixing symlinks and real dirs → False.
- `iterleaves` / `leaves` produce the expected `NodeRef` set after inserts and squashes.

### 4.2 `lib/path_map.py` + `models/lockfile.py` (`unit/test_path_map.py`)

- `PathMap.add` rejects duplicate keys (`KeyError`); `put` overwrites; `get` returns default on miss.
- `LockFile.put` rejects non-SYMLINK nodes (`ValueError`); updates `moduledict`; moving a key between modules updates both module sets.
- `LockFile.module_names()` yields only non-empty modules (empty ones pruned); `module_files(name)` yields the right `NodeRef`s.

### 4.3 `models/node_ref.py` (`unit/test_node_ref.py`)

- `NodeRef(parts, type, module)` via `as_parts` normalises str / list / relative `Path` to a list.
- `for_file`/`for_dir`/`for_link` factories set `LinkType` and `module_name` correctly.
- Equality is by value (NamedTuple); `with_file_type` returns a new ref preserving parts/module.
- `strpath` round-trips with `as_string`.

### 4.4 `models/config.py` (`unit/test_config.py`)

- `normalize_action(None)/""/str → Action.APPLY`; valid `Action` passthrough.
- `normalize_verbosity` clamps to `[0, 2]`; asserts on negative.
- `normalize_existing_file_policy` default `ERROR`; accepts enum and uppercase/lowercase string; rejects garbage with `ValueError`.
- `get_logging_level`: verbosity 0 → `WARNING`; each step lowers by one level.
- `Config.__init__` validation: bad source/target dir → `TypeError`; bad module → `ValueError`; duplicate modules de-duplicated; default lockfile path.
- *(Depends on the `Path.resolve()` bug being fixed.)*

---

## 5. Mapping table — Stow test file → `stash`

| Stow test file | Status in `stash` | `stash` test module |
| --- | --- | --- |
| `t/stow.t` | ✅ apply | `test_apply.py` |
| `t/unstow.t` | ✅ reverse | `test_reverse.py` |
| `t/foldable.t` | ✅ automatic fold/unfold | `test_folding.py` |
| `t/conflicts.t` | ✅ `ExistingFilePolicy` | `test_conflicts.py` |
| `t/cli.t`, `t/cli_options.t` | ✅ partial (no `.stowrc`) | `test_args.py` |
| `t/spaced_paths.t` | ✅ | `test_paths.py` |
| `t/parent.t` | ✅ (via Config dir checks) | `test_args.py`, `unit/test_config.py` |
| (lockfile — n/a in Stow) | ✅ stash-specific | `test_lockfile.py` |
| `t/ignore.t` | ❌ omitted (`--ignore` not implemented) | — |
| `t/defer.t` | ❌ omitted (`--defer` not implemented) | — |
| `t/override.t` | ❌ omitted (`--override` not implemented) | — |
| `t/dotfiles.t` | ❌ omitted (`--dotfiles` not implemented) | — |
| `t/rc_options.t` | ❌ omitted (no config/`.stowrc`) | — |
| `t/chkdref.t`, `t/link_connections.t` | ⚠️ Stow-internals (Perl); concept covered by `test_lockfile.py` validation | — |

---

## 6. Out of scope (omitted Stow features)

Per the README's "Differences from stow" section, **do not** write tests
expecting these to work (they are intentionally absent):

- `--adopt` — stash is one-way; conflicts handled via `--existing=ERROR` + manual work.
- `--ignore` / ignore lists — assumes the dotfiles repo is under VCS.
- `--defer` / `--override`.
- `--dotfiles` (`.*` ↔ `dot-` translation).
- `.stowrc` / resource files / any persistent configuration ("The app does
  not support any kind of configuration at the moment").
- Multiple stow directories — stash has a single source dir.
- Manual `-R`/`--restow` flag — restow is implicit in the PREPARE stage;
  `-R` means `--reverse` in stash.
- Folding being optional/configurable — folding is always automatic.

If any of these land later, add the corresponding module and an entry to the
table in §5.

---

## 7. Rollout order (suggested)

1. `tests/helpers.py` + `test_smoke.py` (`import stash`, `stash -h`) → **verify:** smoke passes (forces fixing §0 import blockers).
2. `unit/test_config.py` + `test_args.py` → **verify:** all CLI/config behaviours pinned.
3. `test_apply.py` (flat → nested → idempotent → relative-symlink invariant) → **verify:** core happy path.
4. `test_folding.py` → **verify:** fold/unfold/refold.
5. `test_conflicts.py` → **verify:** all three policies + duplicate-module error.
6. `test_reverse.py` → **verify:** unstow semantics + lockfile deletion.
7. `test_lockfile.py` → **verify:** round-trip + validation.
8. `unit/test_file_node.py`, `unit/test_path_map.py`, `unit/test_node_ref.py` → **verify:** data-structure invariants.
9. `test_paths.py` (spaces/unicode/escaping) → **verify:** filesystem edge cases.

Each step is independently verifiable and can be merged before later steps.
