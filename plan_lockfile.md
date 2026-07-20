# Lockfile robustness — two-step fix plan

This plan addresses the lockfile-related correctness gaps surfaced during the
test rollout. It is deliberately split into two ordered steps so that revert
converges to a canonical state *before* lockfile validation is relaxed.

## Background

Two interlocking problems exist today, both rooted in the lockfile being
treated as a strict, all-or-nothing contract:

1. **Revert does not re-fold.** `REVERSE` filters the lockfile and unlinks the
   removed module's leaves; it never re-runs the fold pass or creates links.
   So unstowing one of two modules that shared a directory leaves that
   directory *unfolded* (a real directory with leftover leaf symlinks) instead
   of collapsing it back into a single symlink. Verified: applying `m1`+`m2`
   over a shared `d1`, then `-R m2`, leaves `target/d1` as a real directory
   containing only `d1/a` and a lockfile of `{'m1': ['SYMLINK:d1/a']}`.

2. **Lockfile validation is all-or-nothing and source-coupled.**
   `LockFileProvider.get(strict=True)` validates *every* entry and aborts the
   whole operation if *any* fails. The SYMLINK case gates on `source.exists()`
   (fires before any escape check), so a moved/deleted/renamed source file —
   even in an unrelated module — blocks every operation with
   `ValueError: Detected N errors while parsing lockfile`. Verified: deleting
   `m2/b` makes `stash -R m1` impossible.

The lockfile exists to avoid walking `$HOME` (browser caches, shared state)
and to track applied configs that may live outside `~/.config`. Both steps
below preserve those purposes: neither adds filesystem walking, and the
lockfile remains the authoritative enumerator of managed paths.

## Goals

- Step 1: `REVERSE` converges the filesystem and lockfile to the same canonical
  (folded) state a fresh `APPLY` would produce — no unfolded remnants.
- Step 2: lockfile validation tolerates drift (moves, deletions, renames) per
  entry instead of aborting globally, while still rejecting genuinely foreign
  state.

## Non-goals (tracked separately in `TODO.md`)

- Unfold-on-second-module (the inverse transformation, `§3.4.3`).
- Clean-up of empty parent directories after unstow (`§3.3.6`).
- The escaping-source-symlink lockfile validation test (`§3.6.5`).

---

## Step 1 — Re-folding on revert

### Problem

After unstowing one of several modules that shared a directory, the shared
directory is left as a real directory with the remaining module's leaf
symlinks, instead of folding back into a single symlink owned by the remaining
module. The lockfile records the unfolded entry (`d1/a`) rather than the folded
one (`d1`). This is an inconsistency a subsequent `APPLY` would want to repair,
and it is the "stale link" residue revert must not leave behind.

### Current behaviour

`stash.py` `REVERSE` case calls only `ApplyAction.remove_nodes()` (unlink the
reversed module's leaves) and `put(target_state)` where `target_state` is
produced by `ReverseAction.get_target_state()` — which merely *filters* the
lockfile by module. No fold pass runs; no links are created.

Separately, folding currently only works for target paths that do not already
exist: `ApplyAction.link_nodes` creates a folded symlink at `P`, but if `P`
exists as a real directory it is treated as a conflict (ERROR) or an overwrite,
not as a directory to be collapsed. So converging an unfolded directory into a
folded symlink is not implemented anywhere yet.

### Target behaviour

`stash -R <module>` leaves the tree exactly as a fresh `stash -A <remaining>`
would: shared directories that become single-owner again collapse back into
one relative symlink, and the lockfile records the folded entry.

### Approach

Make `REVERSE` compute the canonical folded target state for the *remaining*
modules and converge the filesystem to it, rather than filtering and unlinking.

1. Determine the remaining modules (all lockfile modules minus the reversed
   ones) and run the existing prepare/fold pipeline over their current source
   contents, producing a folded `target_state`. Reuse `PrepareAction` /
   `FileNode.squash` rather than duplicating fold logic.
2. Converge with the full apply pipeline (`remove_nodes` + `link_nodes`), not
   `remove_nodes` alone.
3. Add the missing **directory → symlink fold** transformation: when a folded
   symlink in `target_state` replaces a real directory in the target whose
   managed contents are being superseded, remove those (now-redundant) managed
   leaves, `rmdir` the emptied directory, then create the symlink. The leaves
   are known to be stash-managed via `source_state`, so this is safe and does
   not touch unmanaged contents.

   Implementation choice to settle during the change: extend `link_nodes` to
   fold over a managed directory (keeps apply and revert sharing one
   convergence path), or add a dedicated post-removal refold pass on the
   revert path (more contained, but duplicates fold logic). Prefer the shared
   path unless it proves invasive.

### Verification (tests)

- **New** (`test_reverse.py`): apply `m1`+`m2` over a shared `d1`, then
  `-R m2` → `target/d1` becomes a single relative symlink to
  `source/m1/d1`; lockfile is `{'m1': ['SYMLINK:d1']}`.
- **New**: post-revert state equals a fresh apply of the remaining module
  (byte-identical lockfile, same symlink layout).
- **New**: reverting the last remaining owner of a directory still removes it
  cleanly (no stray folded symlink to a now-unstowed module).
- Update the `test_reverse.py` and `test_folding.py` docstrings: remove the
  refold-after-reverse deferral notes; move the still-deferred items to
  `TODO.md` if not already there.
- Full suite stays green; `make format` clean.

### Risks

- The directory → symlink fold is the genuinely new piece; it must only
  collapse directories whose remaining contents are all stash-managed and all
  owned by one module, or it could destroy user data. Tests must pin the
  "mixed managed + unmanaged contents ⇒ do not fold" case.
- Dry-run reverse (`-Rn`) must report the planned fold, not just deletions.

---

## Step 2 — Relax lockfile provider checks (middle ground)

### Problem

`get(strict=True)` aborts the entire operation if any single lockfile entry
fails validation, and the SYMLINK case fails on `source.exists()` — so moved,
deleted, or renamed source files (even in modules unrelated to the current
operation) lock the user out of stash until they hand-edit `Linkfile.lock`.

### Current behaviour

`is_valid_node` for a SYMLINK entry requires `source.exists()`, then checks the
target is a symlink resolving into the *specific* claimed module via
`is_symlink_target_outside` (`resolve(strict=True)`, which raises on broken
links). `get()` sums failures across all entries and raises if any is invalid.

### Target behaviour

The lockfile stays the authoritative *enumerator* of managed paths (so `$HOME`
is never walked), but per-entry validation becomes tolerant and non-aborting:

- a target entry is "valid enough" if it is a symlink whose link target lies
  under `source_dir` (i.e. it is still a stash-controlled link) — checked with
  a single anchored `readlink` / `resolve(strict=False)`, robust to broken
  links and requiring no source existence;
- drift is reconciled during prepare (move ⇒ reassign to the new owning module;
  delete ⇒ clean up the dangling link) rather than rejected up front;
- one drifted entry never blocks operations on other modules.

Stale entries do **not** accumulate: every `APPLY` regenerates the lockfile
wholesale from the module scan (`put(target_state)` overwrites the file), so
moved/deleted entries are dropped on the next apply. (`REVERSE` and `-P` do not
regenerate, so drift can persist transiently until the next apply — but cannot
grow.)

### Approach

1. In `is_valid_node`, replace the `source.exists()` gate and the
   "resolves into this specific module" target check with a single
   stash-controlled check: `target.is_symlink() and
   target.resolve(strict=False).is_relative_to(self.source_dir)`. Drop the
   `source.exists()` requirement for SYMLINK entries.
2. In `get()`, stop raising on `error_count > 0`; keep the valid entries and
   handle stale ones per-entry (carry them through so prepare can reconcile,
   or drop them — decide during implementation; reconcile is preferred since
   prepare already diff-drives the outcome).
3. Keep `is_symlink_target_outside` strict where it guards *apply-time*
   collection (`PlannedFilesCollector`), so genuinely escaping source symlinks
   are still rejected when linking.

No new filesystem walking is introduced: every check operates on paths already
in the lockfile or already touched by the scoped target scan.

### Verification (tests)

- **Move between modules** (the scenario traced earlier): `f1` moves `m1→m2`,
  re-apply ⇒ `target/f1` re-points to `source/m2/f1`, lockfile becomes
  `{'m2': ['SYMLINK:f1']}`, no error.
- **Deleted source file**: remove `m1/f1`, re-apply ⇒ dangling link removed,
  lockfile no longer lists it, no error.
- **Mixed modules**: one module's source gone ⇒ operations on the other
  modules still succeed (the motivating case from the README corner note).
- **Foreign target still rejected**: a target entry that is a real file or a
  symlink pointing outside `source_dir` ⇒ that entry is treated as invalid
  (not silently adopted).
- **Broken symlink**: a stash-controlled but dangling target ⇒ classified as
  stash-controlled (not "outside"), so it can be reconciled/cleaned.
- Update `README.md` "Corner cases": the removal/move/rename limitations are
  resolved; update `TODO.md` and the `test_conflicts.py`/`test_lockfile.py`
  docstrings accordingly.

### Risks

- **Loss of loud drift detection.** Today "Detected N errors…" is intentionally
  noisy; after this, drift is silently reconciled. Mitigation: log (warning)
  each reconciled/removed entry so the user still sees what happened.
- **Move vs delete vs rename ambiguity** in edge cases during reconciliation;
  tests must cover the distinct outcomes (re-point vs remove).
- **Reconciliation must not search the target tree.** Decisions derive from the
  module source scan (authoritative) + the lockfile path per entry — never from
  walking the target. Add an explicit test asserting the target walk never
  descends outside module-named directories (the "never walk caches"
  invariant).

---

## Ordering and why

Step 1 before Step 2:

- Step 1 guarantees `REVERSE` leaves a canonical (folded) state, so the
  lockfile always reflects a consistent structure after any operation.
- If Step 2 landed first, the relaxed lockfile would also tolerate the
  inconsistent *unfolded* remnants that today's revert produces, letting them
  persist and collide with a later apply's desired fold. Step 1 removes that
  failure mode first.
- Step 1 also delivers the directory → symlink fold primitive that keeps the
  post-relaxation state convergent.

## Out of scope (unchanged)

- Unfold-on-second-module (`§3.4.3`).
- Empty-parent-directory cleanup after unstow (`§3.3.6`).
- Escaping-source-symlink lockfile validation test (`§3.6.5`).
- Any change to the `$HOME` walk scope — the bounded scan
  (top-level `iterdir` + descent only into module-named directories) is
  preserved exactly by both steps.
