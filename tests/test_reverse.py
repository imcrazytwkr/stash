"""REVERSE ("unstow") tests (plan_tests.md §3.3).

Pins the core unstow behaviour, including re-folding a shared directory back
into a single symlink once it becomes single-owner again:

  * full reverse removes every link of the module and deletes the lockfile;
  * reversing one of several modules leaves the others intact;
  * reversing a module that was never applied is a warned no-op;
  * ``-Rn`` (dry-run) logs the planned deletions/links but changes nothing;
  * reversing twice is idempotent;
  * reversing one owner of a shared directory re-folds it to the remaining
    owner, matching a fresh apply of that owner;
  * when a shared directory still holds unmanaged content, re-folding is
    skipped (the directory stays unfolded) rather than destroying it.

Clean-up of now-empty parent directories after the leaves are removed
(plan §3.3.6) is still not covered, so re-folding of *nested* shared trees
(which would need it) is not exercised here.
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

            with self.assertLogs("actions.abstract_prepare", level="INFO") as cm:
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

    def test_reverse_refolds_shared_directory(self):
        with stash_env("m1", "m2") as (source, target):
            make_file(source, "m1", "d1", "a")
            make_file(source, "m1", "d1", "b")
            make_file(source, "m2", "d1", "c")
            apply(source, target, "m1", "m2")  # d1 shared -> real dir, 3 leaf symlinks
            self.assertTrue((target / "d1").is_dir())
            self.assertFalse((target / "d1").is_symlink())

            reverse(source, target, "m2")

            # d1 collapses back to a single symlink owned by m1
            assert_rel_symlink(self, target / "d1", source / "m1" / "d1")
            self.assertEqual(read_lockfile(source), {"m1": ["SYMLINK:d1"]})

    def test_reverse_result_matches_fresh_apply(self):
        with stash_env("m1", "m2") as (src1, tgt1):
            make_file(src1, "m1", "d1", "a")
            make_file(src1, "m1", "d1", "b")
            make_file(src1, "m2", "d1", "c")
            apply(src1, tgt1, "m1", "m2")
            reverse(src1, tgt1, "m2")

            # independently, a fresh tree applying only m1
            with stash_env("m1") as (src2, tgt2):
                make_file(src2, "m1", "d1", "a")
                make_file(src2, "m1", "d1", "b")
                apply(src2, tgt2, "m1")

                self.assertEqual(read_lockfile(src1), read_lockfile(src2))
                self.assertTrue((tgt1 / "d1").is_symlink())
                self.assertTrue((tgt2 / "d1").is_symlink())

    def test_reverse_last_owner_removes_folded_dir(self):
        with stash_env() as (source, target):
            make_file(source, "m1", "d1", "a")
            make_file(source, "m1", "d1", "b")
            apply(source, target, "m1")  # d1 folded -> target/d1 is a symlink
            self.assertTrue((target / "d1").is_symlink())

            reverse(source, target, "m1")

            self.assertFalse((target / "d1").exists())
            self.assertFalse((source / "Linkfile.lock").exists())

    def test_reverse_keeps_unmanaged_content_and_skips_fold(self):
        with stash_env("m1", "m2") as (source, target):
            make_file(source, "m1", "d1", "a")
            make_file(source, "m1", "d1", "b")
            make_file(source, "m2", "d1", "c")
            apply(source, target, "m1", "m2")
            (target / "d1" / "userfile").write_text("mine")  # unmanaged content

            reverse(source, target, "m2")

            # userfile blocks the fold, so d1 stays a real directory ...
            self.assertTrue((target / "d1").is_dir())
            self.assertFalse((target / "d1").is_symlink())
            # ... m1's links and the user's file survive, m2's link is gone
            self.assertEqual((target / "d1" / "userfile").read_text(), "mine")
            assert_rel_symlink(self, target / "d1" / "a", source / "m1" / "d1" / "a")
            assert_rel_symlink(self, target / "d1" / "b", source / "m1" / "d1" / "b")
            self.assertFalse((target / "d1" / "c").exists())
            self.assertEqual(
                read_lockfile(source), {"m1": ["SYMLINK:d1/a", "SYMLINK:d1/b"]}
            )

    def test_reverse_cleans_up_empty_parent_dirs(self):
        with stash_env("m1", "m2") as (source, target):
            make_file(source, "m1", "d1", "a")
            make_file(source, "m2", "d1", "b")
            apply(source, target, "m1", "m2")  # d1 shared, real dir

            reverse(source, target, "m1")  # remove d1/a; d1 still has d1/b
            self.assertTrue((target / "d1").is_dir())

            reverse(source, target, "m2")  # remove d1/b; d1 now empty
            self.assertFalse((target / "d1").exists())

    def test_reverse_cleans_up_nested_empty_dirs(self):
        with stash_env() as (source, target):
            make_file(source, "m1", "d1", "d2", "d3", "f")
            apply(source, target, "m1")  # d1/d2/d3 real dirs holding one symlink

            reverse(source, target, "m1")
            self.assertFalse((target / "d1").exists())  # all ancestors cleaned

    def test_reverse_preserves_dirs_with_unmanaged_content(self):
        with stash_env("m1", "m2") as (source, target):
            make_file(source, "m1", "d1", "a")
            make_file(source, "m2", "d1", "b")
            apply(source, target, "m1", "m2")  # d1 shared, real dir
            (target / "d1" / "userfile").write_text("mine")

            reverse(source, target, "m1", "m2")  # remove all links; userfile stays
            self.assertTrue((target / "d1").is_dir())
            self.assertEqual((target / "d1" / "userfile").read_text(), "mine")


if __name__ == "__main__":
    unittest.main()
