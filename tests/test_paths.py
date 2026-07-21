"""Filesystem edge-case tests (plan_tests.md §3.7).

Covers names with spaces, unicode filenames, symlinks inside a module
(pointing within it vs. escaping it) and deeply nested trees.
"""

import unittest
from pathlib import Path

import stash

from tests.helpers import assert_rel_symlink, make_file, read_lockfile, stash_env


def apply(source: Path, target: Path, *modules: str) -> None:
    stash.main(["-A", "-s", str(source), "-t", str(target), *modules])


def reverse(source: Path, target: Path, *args: str) -> None:
    stash.main(["-R", "-s", str(source), "-t", str(target), *args])


class PathsEdgeCaseTest(unittest.TestCase):

    def test_paths_with_spaces(self):
        with stash_env() as (source, target):
            make_file(source, "m1", "my dir", "my config.conf")

            apply(source, target, "m1")

            assert_rel_symlink(
                self,
                target / "my dir" / "my config.conf",
                source / "m1" / "my dir" / "my config.conf",
            )
            self.assertEqual(
                read_lockfile(source),
                {"m1": ["SYMLINK:my dir/my config.conf"]},
            )

            reverse(source, target, "m1")
            self.assertFalse((target / "my dir" / "my config.conf").exists())

    def test_unicode_filenames(self):
        with stash_env() as (source, target):
            make_file(source, "m1", "café.txt")
            make_file(source, "m1", "d1", "naïve")

            apply(source, target, "m1")

            assert_rel_symlink(self, target / "café.txt", source / "m1" / "café.txt")
            assert_rel_symlink(
                self, target / "d1" / "naïve", source / "m1" / "d1" / "naïve"
            )
            # ensure_ascii=False round-trips unicode through the lockfile
            self.assertEqual(
                read_lockfile(source),
                {"m1": ["SYMLINK:café.txt", "SYMLINK:d1/naïve"]},
            )

    def test_intra_module_symlink_is_linked(self):
        with stash_env() as (source, target):
            real = make_file(source, "m1", "real")
            (source / "m1" / "link").symlink_to(real)  # points inside m1

            apply(source, target, "m1")

            assert_rel_symlink(self, target / "real", source / "m1" / "real")
            assert_rel_symlink(self, target / "link", source / "m1" / "link")
            self.assertEqual(
                set(read_lockfile(source)["m1"]),
                {"SYMLINK:link", "SYMLINK:real"},
            )

    def test_escaping_symlink_is_warned_and_skipped(self):
        with stash_env() as (source, target):
            make_file(source, "m1", "real")
            sibling = make_file(source, "sibling.txt")  # in source, outside m1
            (source / "m1" / "escape").symlink_to(sibling)

            with self.assertLogs(level="WARNING") as cm:
                apply(source, target, "m1")

            self.assertTrue(any("escape" in line for line in cm.output))
            # the real file links normally; the escaping symlink does not
            assert_rel_symlink(self, target / "real", source / "m1" / "real")
            self.assertFalse((target / "escape").exists())
            self.assertEqual(read_lockfile(source), {"m1": ["SYMLINK:real"]})

    def test_deeply_nested_tree(self):
        with stash_env() as (source, target):
            make_file(source, "m1", "d1", "d2", "d3", "d4", "file")

            apply(source, target, "m1")

            leaf = target / "d1" / "d2" / "d3" / "d4" / "file"
            assert_rel_symlink(
                self, leaf, source / "m1" / "d1" / "d2" / "d3" / "d4" / "file"
            )
            # every ancestor is a real directory, never a symlink
            for ancestor in ("d1", "d1/d2", "d1/d2/d3", "d1/d2/d3/d4"):
                self.assertTrue((target / ancestor).is_dir())
                self.assertFalse((target / ancestor).is_symlink())

    def test_foreign_symlink_in_descended_dir_survives_reapply(self):
        with stash_env() as (source, target):
            make_file(source, "m1", "d1", "real")
            apply(source, target, "m1")

            # user places a foreign symlink inside the descended d1 dir
            sibling = make_file(source, "sibling.txt")  # in source, outside m1
            (target / "d1" / "foreign").symlink_to(sibling)

            # re-apply must not crash; the foreign symlink is treated as a
            # file (unmanaged content), not asserted on
            apply(source, target, "m1")

            # foreign symlink survives (not managed by stash)
            self.assertTrue((target / "d1" / "foreign").is_symlink())
            # managed link still works
            assert_rel_symlink(
                self, target / "d1" / "real", source / "m1" / "d1" / "real"
            )


if __name__ == "__main__":
    unittest.main()
