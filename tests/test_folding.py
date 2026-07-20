"""Folding tests (plan_tests.md §3.4).

"Folding" is stash's automatic collapsing of a directory whose every leaf is a
relative symlink owned by a single module into one symlink to that module's
directory. These tests pin the cases reachable on a plain APPLY:

  * a fully-owned subtree folds to a single symlink;
  * a subtree shared between modules does NOT fold;
  * folding rolls up across mixed depths when one module owns everything;
  * the target root is never folded, even when every top-level entry is a
    symlink from one module.

Refold-after-reverse
(§3.4.4) is covered in test_reverse.py.
"""

import unittest
from pathlib import Path

import stash

from tests.helpers import assert_rel_symlink, make_file, read_lockfile, stash_env


def apply(source: Path, target: Path, *modules: str) -> None:
    stash.main(["-A", "-s", str(source), "-t", str(target), *modules])


class FoldingTest(unittest.TestCase):

    def test_fold_fully_owned_subtree(self):
        with stash_env() as (source, target):
            make_file(source, "m1", "d1", "a")
            make_file(source, "m1", "d1", "b")

            apply(source, target, "m1")

            # d1 is fully owned by m1 -> folded into a single symlink
            assert_rel_symlink(self, target / "d1", source / "m1" / "d1")
            self.assertEqual(read_lockfile(source), {"m1": ["SYMLINK:d1"]})

    def test_no_fold_when_shared_between_modules(self):
        with stash_env("m1", "m2") as (source, target):
            make_file(source, "m1", "d1", "a")
            make_file(source, "m2", "d1", "b")

            apply(source, target, "m1", "m2")

            # d1 holds links from two modules -> stays a real directory ...
            self.assertTrue((target / "d1").is_dir())
            self.assertFalse((target / "d1").is_symlink())
            # ... with one leaf symlink per module
            assert_rel_symlink(self, target / "d1" / "a", source / "m1" / "d1" / "a")
            assert_rel_symlink(self, target / "d1" / "b", source / "m2" / "d1" / "b")
            lock = read_lockfile(source)
            self.assertEqual(lock["m1"], ["SYMLINK:d1/a"])
            self.assertEqual(lock["m2"], ["SYMLINK:d1/b"])

    def test_fold_rolls_up_across_mixed_depths(self):
        with stash_env() as (source, target):
            make_file(source, "m1", "d1", "a")
            make_file(source, "m1", "d1", "sub", "b")

            apply(source, target, "m1")

            # every leaf under d1 belongs to m1 -> the whole subtree folds
            assert_rel_symlink(self, target / "d1", source / "m1" / "d1")
            self.assertEqual(read_lockfile(source), {"m1": ["SYMLINK:d1"]})

    def test_root_never_folds(self):
        with stash_env() as (source, target):
            make_file(source, "m1", "f1")
            make_file(source, "m1", "d1", "a")
            make_file(source, "m1", "d1", "b")

            apply(source, target, "m1")

            # the target directory itself stays a real directory ...
            self.assertTrue(target.is_dir())
            self.assertFalse(target.is_symlink())
            # ... even though every top-level entry is a symlink owned by m1
            assert_rel_symlink(self, target / "f1", source / "m1" / "f1")
            assert_rel_symlink(self, target / "d1", source / "m1" / "d1")
            self.assertEqual(
                sorted(read_lockfile(source)["m1"]),
                ["SYMLINK:d1", "SYMLINK:f1"],
            )

    def test_unfold_on_second_module(self):
        with stash_env("m1", "m2") as (source, target):
            make_file(source, "m1", "d1", "a")
            make_file(source, "m1", "d1", "b")
            make_file(source, "m2", "d1", "c")

            # apply m1 alone -> d1 folds to a single symlink
            apply(source, target, "m1")
            self.assertTrue((target / "d1").is_symlink())

            # apply m1 + m2 -> d1 must unfold to a real dir with individual links
            apply(source, target, "m1", "m2")
            self.assertTrue((target / "d1").is_dir())
            self.assertFalse((target / "d1").is_symlink())
            assert_rel_symlink(self, target / "d1" / "a", source / "m1" / "d1" / "a")
            assert_rel_symlink(self, target / "d1" / "b", source / "m1" / "d1" / "b")
            assert_rel_symlink(self, target / "d1" / "c", source / "m2" / "d1" / "c")
            lock = read_lockfile(source)
            self.assertEqual(lock["m1"], ["SYMLINK:d1/a", "SYMLINK:d1/b"])
            self.assertEqual(lock["m2"], ["SYMLINK:d1/c"])


if __name__ == "__main__":
    unittest.main()
