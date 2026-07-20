"""APPLY ("stow") happy-path tests (plan_tests.md §3.2).

Exercises ``stash.main(["-A", ...])`` end to end against a throwaway
source/target tree and pins the core linking behaviour: single files,
nested trees, idempotent re-apply, independent multi-module apply, unfolding
into a pre-existing real target dir, and the relative-symlink invariant.
"""

import os
import unittest
from pathlib import Path

import stash

from tests.helpers import (
    assert_rel_symlink,
    make_file,
    read_lockfile,
    stash_env,
)


def apply(source: Path, target: Path, *modules: str) -> None:
    stash.main(["-A", "-s", str(source), "-t", str(target), *modules])


def _symlinks_under(root: Path) -> list[Path]:
    return [p for p in root.rglob("*") if p.is_symlink()]


class ApplyHappyPathTest(unittest.TestCase):

    def test_single_flat_file(self):
        with stash_env() as (source, target):
            make_file(source, "m1", "f1")
            apply(source, target, "m1")

            assert_rel_symlink(self, target / "f1", source / "m1" / "f1")
            self.assertEqual(read_lockfile(source), {"m1": ["SYMLINK:f1"]})

    def test_nested_directories(self):
        with stash_env() as (source, target):
            make_file(source, "m1", "d1", "d2", "file")

            apply(source, target, "m1")

            # parent dirs are created as real directories (not folded) ...
            self.assertTrue((target / "d1").is_dir())
            self.assertFalse((target / "d1").is_symlink())
            self.assertTrue((target / "d1" / "d2").is_dir())
            self.assertFalse((target / "d1" / "d2").is_symlink())
            # ... and the leaf is a relative symlink
            assert_rel_symlink(
                self,
                target / "d1" / "d2" / "file",
                source / "m1" / "d1" / "d2" / "file",
            )
            self.assertEqual(read_lockfile(source), {"m1": ["SYMLINK:d1/d2/file"]})

    def test_idempotent_reapply_changes_nothing(self):
        with stash_env() as (source, target):
            make_file(source, "m1", "f1")
            apply(source, target, "m1")

            lock_before = read_lockfile(source)
            tree_before = sorted(str(p.relative_to(target)) for p in target.rglob("*"))

            apply(source, target, "m1")  # second apply must be a no-op

            self.assertEqual(read_lockfile(source), lock_before)
            self.assertEqual(
                sorted(str(p.relative_to(target)) for p in target.rglob("*")),
                tree_before,
            )

    def test_two_independent_modules(self):
        with stash_env("m1", "m2") as (source, target):
            make_file(source, "m1", "f1")
            make_file(source, "m2", "f2")

            apply(source, target, "m1", "m2")

            assert_rel_symlink(self, target / "f1", source / "m1" / "f1")
            assert_rel_symlink(self, target / "f2", source / "m2" / "f2")
            lock = read_lockfile(source)
            self.assertEqual(set(lock), {"m1", "m2"})
            self.assertEqual(lock["m1"], ["SYMLINK:f1"])
            self.assertEqual(lock["m2"], ["SYMLINK:f2"])

    def test_apply_into_preexisting_real_dir(self):
        with stash_env() as (source, target):
            make_file(source, "m1", "d1", "file")
            (target / "d1").mkdir()  # a real, pre-existing target directory

            apply(source, target, "m1")

            self.assertTrue((target / "d1").is_dir())
            self.assertFalse((target / "d1").is_symlink())
            assert_rel_symlink(
                self,
                target / "d1" / "file",
                source / "m1" / "d1" / "file",
            )

    def test_every_link_is_relative(self):
        # cross-cutting invariant from the README: relative symlinks only
        with stash_env() as (source, target):
            make_file(source, "m1", "f1")
            make_file(source, "m1", "d1", "f2")

            apply(source, target, "m1")

            links = _symlinks_under(target)
            self.assertTrue(links, "expected at least one symlink in target")
            for link in links:
                self.assertFalse(os.path.isabs(os.readlink(link)), link)

    def test_unknown_module_is_rejected(self):
        # module resolution/validation lives in the action now, not Config
        with stash_env() as (source, target):
            make_file(source, "m1", "f1")
            with self.assertRaises(ValueError):
                apply(source, target, "ghost")


if __name__ == "__main__":
    unittest.main()
