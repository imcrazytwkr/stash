"""Conflict & existing-file-policy tests (plan_tests.md §3.5).

Pins the three ``--existing`` policies against a pre-existing *real* file in
the target tree, plus the duplicate-file-across-modules error:

  * ERROR  (default) -> ValueError, nothing linked, no lockfile written;
  * KEEP          -> the real file is preserved, clean files still link;
  * OVERWRITE    -> the real file is replaced by a relative symlink;
  * duplicate    -> PlannedFilesCollector rejects a path present in two modules.

The managed-symlink reassignment case (§3.4.4) is deferred: it both collides
with the duplicate-file detection and needs ``link_nodes`` to replace an
existing managed symlink rather than raise.
"""

import unittest
from pathlib import Path

import stash

from tests.helpers import assert_rel_symlink, make_file, read_lockfile, stash_env


def apply(source: Path, target: Path, *modules: str, policy: str = None) -> None:
    argv = ["-A", "-s", str(source), "-t", str(target)]
    if policy is not None:
        argv += ["--existing", policy]
    argv += list(modules)
    stash.main(argv)


class ConflictTest(unittest.TestCase):

    def test_error_policy_raises_on_real_file_conflict(self):
        with stash_env() as (source, target):
            make_file(source, "m1", "f1")
            (target / "f1").write_text("original")  # pre-existing real file

            with self.assertRaises(ValueError) as ctx:
                apply(source, target, "m1")  # default policy = ERROR

            self.assertIn("conflict", str(ctx.exception).lower())
            # nothing changed: f1 is still a real file, no lockfile written
            self.assertTrue((target / "f1").is_file())
            self.assertFalse((target / "f1").is_symlink())
            self.assertFalse((source / "Linkfile.lock").exists())

    def test_keep_policy_preserves_real_file(self):
        with stash_env() as (source, target):
            make_file(source, "m1", "f1")  # conflicts with target
            make_file(source, "m1", "f2")  # clean
            (target / "f1").write_text("original")

            apply(source, target, "m1", policy="KEEP")

            # conflicting real file is preserved ...
            self.assertTrue((target / "f1").is_file())
            self.assertFalse((target / "f1").is_symlink())
            self.assertEqual((target / "f1").read_text(), "original")
            # ... while the clean file links normally
            assert_rel_symlink(self, target / "f2", source / "m1" / "f2")
            self.assertEqual(read_lockfile(source), {"m1": ["SYMLINK:f2"]})

    def test_overwrite_policy_replaces_real_file(self):
        with stash_env() as (source, target):
            make_file(source, "m1", "f1")
            (target / "f1").write_text("original")

            apply(source, target, "m1", policy="OVERWRITE")

            # real file replaced by a relative symlink into the module
            assert_rel_symlink(self, target / "f1", source / "m1" / "f1")
            self.assertEqual(read_lockfile(source), {"m1": ["SYMLINK:f1"]})

    def test_duplicate_file_across_modules_raises(self):
        with stash_env("m1", "m2") as (source, target):
            make_file(source, "m1", "d1", "f")
            make_file(source, "m2", "d1", "f")

            with self.assertRaises(ValueError) as ctx:
                apply(source, target, "m1", "m2")

            self.assertIn("multiple modules", str(ctx.exception).lower())
            # nothing was linked and no lockfile was written
            self.assertFalse((target / "d1").exists())
            self.assertFalse((source / "Linkfile.lock").exists())


if __name__ == "__main__":
    unittest.main()
