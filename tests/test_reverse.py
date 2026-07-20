"""REVERSE ("unstow") tests (plan_tests.md §3.3), without automatic re-folding.

Pins the core unstow behaviour against throwaway source/target trees:

  * full reverse removes every link of the module and deletes the lockfile;
  * reversing one of several modules leaves the others intact;
  * reversing a module that was never applied is a warned no-op;
  * ``-Rn`` (dry-run) logs the planned deletions but changes nothing;
  * reversing twice is idempotent (the second call is a warned no-op).

Two stow-parity behaviours are deliberately NOT covered here and will be
revisited later:

  * automatic re-folding after reverse (plan §3.4.4 / TODO.md) -- the REVERSE
    flow only unlinks, it never re-runs the fold pass or creates links, so a
    directory that becomes single-owner again is left unfolded;
  * clean-up of now-empty parent directories after the leaves are removed.

All scenarios therefore use top-level files to avoid depending on either.
"""

import unittest
from pathlib import Path

import stash

from tests.helpers import assert_rel_symlink, make_file, read_lockfile, stash_env


def apply(source: Path, target: Path, *modules: str) -> None:
    stash.main(["-A", "-s", str(source), "-t", str(target), *modules])


def reverse(source: Path, target: Path, *args: str) -> None:
    stash.main(["-R", "-s", str(source), "-t", str(target), *args])


class ReverseTest(unittest.TestCase):

    def test_full_reverse_removes_links_and_deletes_lockfile(self):
        with stash_env() as (source, target):
            make_file(source, "m1", "f1")
            apply(source, target, "m1")

            reverse(source, target, "m1")

            self.assertFalse((target / "f1").exists())
            self.assertFalse((source / "Linkfile.lock").exists())

    def test_reverse_one_of_several_keeps_others(self):
        with stash_env("m1", "m2") as (source, target):
            make_file(source, "m1", "f1")
            make_file(source, "m2", "f2")
            apply(source, target, "m1", "m2")

            reverse(source, target, "m1")

            # m1's link is gone, m2's is untouched, lockfile keeps only m2
            self.assertFalse((target / "f1").exists())
            assert_rel_symlink(self, target / "f2", source / "m2" / "f2")
            self.assertEqual(read_lockfile(source), {"m2": ["SYMLINK:f2"]})

    def test_reverse_not_applied_module_is_warned_noop(self):
        with stash_env() as (source, target):
            make_file(source, "m1", "f1")
            # nothing has been applied yet

            with self.assertLogs("actions.reverse", level="WARNING") as cm:
                reverse(source, target, "m1")

            self.assertTrue(any("not currently applied" in line for line in cm.output))
            self.assertFalse((target / "f1").exists())
            self.assertFalse((source / "Linkfile.lock").exists())

    def test_dry_run_reverse_logs_but_changes_nothing(self):
        with stash_env() as (source, target):
            make_file(source, "m1", "f1")
            apply(source, target, "m1")
            lock_before = read_lockfile(source)

            with self.assertLogs("actions.reverse", level="INFO") as cm:
                reverse(source, target, "-n", "m1")  # -n = dry run

            # the planned deletion is reported ...
            self.assertTrue(any("D:" in line for line in cm.output))
            # ... but nothing on disk changed
            assert_rel_symlink(self, target / "f1", source / "m1" / "f1")
            self.assertEqual(read_lockfile(source), lock_before)

    def test_reverse_is_idempotent(self):
        with stash_env() as (source, target):
            make_file(source, "m1", "f1")
            apply(source, target, "m1")
            reverse(source, target, "m1")

            # reversing again (nothing applied now) must not raise
            reverse(source, target, "m1")

            self.assertFalse((target / "f1").exists())
            self.assertFalse((source / "Linkfile.lock").exists())


if __name__ == "__main__":
    unittest.main()
