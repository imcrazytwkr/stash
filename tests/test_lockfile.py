"""Lockfile provider tests (plan_tests.md §3.6).

Pins the on-disk lockfile behaviour of ``LockFileProvider``:

  * round-trip -- ``apply`` writes a lockfile a fresh ``-P`` reads back as a
    no-diff state;
  * a module referenced by the lockfile but missing on disk is warned and
    dropped (no longer fatal);
  * a lockfile entry whose target is no longer a stash-controlled symlink is
    skipped (warned, not fatal);
  * ``put`` of an empty lockfile removes the file;
  * ``put`` serialises deterministically (sorted keys + sorted entries);
  * file moves between modules are tolerated -- the symlink is re-pointed
    on the next apply without error.
"""

import shutil
import unittest
from pathlib import Path

import stash
from lib.args import parse_options
from models import LockFile, NodeRef
from providers import LockFileProvider

from tests.helpers import (
    assert_rel_symlink,
    capture_logs,
    make_file,
    read_lockfile,
    stash_env,
    write_lockfile,
)


def apply(source: Path, target: Path, *modules: str) -> None:
    stash.main(["-A", "-s", str(source), "-t", str(target), *modules])


def config_for(source: Path, target: Path, *modules: str):
    return parse_options(["-A", "-s", str(source), "-t", str(target), *modules])


def provider_for(source: Path, target: Path, *modules: str) -> LockFileProvider:
    return LockFileProvider(config_for(source, target, *modules))


class LockFileTest(unittest.TestCase):

    def test_apply_then_prepare_reports_no_diff(self):
        with stash_env() as (source, target):
            make_file(source, "m1", "f1")
            make_file(source, "m1", "d1", "a")

            apply(source, target, "m1")

            self.assertEqual(
                read_lockfile(source),
                {"m1": ["SYMLINK:d1/a", "SYMLINK:f1"]},
            )
            # reading the lockfile back must yield zero link/deletion diffs
            with capture_logs("actions.abstract_prepare") as messages:
                stash.main(["-P", "-s", str(source), "-t", str(target), "m1"])
            self.assertEqual(
                [m for m in messages if "D:" in m or "L:" in m],
                [],
            )

    def test_missing_module_warned_and_dropped(self):
        with stash_env() as (source, target):
            make_file(source, "m1", "f1")
            apply(source, target, "m1")
            lock = read_lockfile(source)
            lock["ghost"] = ["SYMLINK:f1"]
            write_lockfile(source, lock)

            # ghost module is warned + dropped; m1 entries are retained
            with self.assertLogs(level="WARNING") as cm:
                result = provider_for(source, target, "m1").get()

            self.assertTrue(any("ghost" in line for line in cm.output))
            self.assertEqual(set(result.module_names()), {"m1"})

    def test_non_strict_get_drops_missing_module(self):
        with stash_env() as (source, target):
            make_file(source, "m1", "f1")
            apply(source, target, "m1")
            lock = read_lockfile(source)
            lock["ghost"] = ["SYMLINK:f1"]
            write_lockfile(source, lock)

            with self.assertLogs(level="WARNING") as cm:
                result = provider_for(source, target, "m1").get(strict=False)

            self.assertTrue(any("ghost" in line for line in cm.output))
            # ghost dropped, the real module is retained
            self.assertEqual(set(result.module_names()), {"m1"})

    def test_invalid_target_skipped_on_read(self):
        with stash_env() as (source, target):
            make_file(source, "m1", "f1")
            apply(source, target, "m1")
            (target / "f1").unlink()  # break the managed symlink

            # the invalid entry is skipped (warned), not fatal
            with self.assertLogs(level="WARNING") as cm:
                result = provider_for(source, target, "m1").get()

            self.assertTrue(any("f1" in line for line in cm.output))
            self.assertTrue(result.is_empty())

    def test_put_empty_removes_lockfile(self):
        with stash_env() as (source, target):
            make_file(source, "m1", "f1")
            apply(source, target, "m1")
            self.assertTrue((source / "Linkfile.lock").exists())

            provider_for(source, target, "m1").put(LockFile())

            self.assertFalse((source / "Linkfile.lock").exists())

    def test_put_is_deterministic(self):
        with stash_env() as (source, target):
            provider = provider_for(source, target, "m1")
            lockfile = LockFile()
            # inserted in non-sorted order on purpose
            for name in ("z", "a", "m"):
                lockfile.add([name], NodeRef.for_link([name], "m1"))

            provider.put(lockfile)
            first = (source / "Linkfile.lock").read_text()
            provider.put(lockfile)
            second = (source / "Linkfile.lock").read_text()

            self.assertEqual(first, second)
            self.assertEqual(
                read_lockfile(source),
                {"m1": ["SYMLINK:a", "SYMLINK:m", "SYMLINK:z"]},
            )

    def test_lockfile_tolerates_moved_file(self):
        with stash_env("m1", "m2") as (source, target):
            make_file(source, "m1", "f1")
            apply(source, target, "m1")
            self.assertEqual(read_lockfile(source), {"m1": ["SYMLINK:f1"]})

            # move f1 from m1 to m2 in the source tree
            import shutil

            shutil.move(str(source / "m1" / "f1"), str(source / "m2" / "f1"))

            # re-apply both modules: no crash, symlink re-points to m2
            apply(source, target, "m1", "m2")
            assert_rel_symlink(self, target / "f1", source / "m2" / "f1")
            self.assertEqual(read_lockfile(source), {"m2": ["SYMLINK:f1"]})

    def test_lockfile_cleans_up_deleted_file(self):
        with stash_env() as (source, target):
            make_file(source, "m1", "f1")
            apply(source, target, "m1")

            # delete the source file
            (source / "m1" / "f1").unlink()

            # re-apply: the dangling symlink should be removed
            apply(source, target, "m1")
            self.assertFalse((target / "f1").is_symlink())
            self.assertFalse((source / "Linkfile.lock").exists())


if __name__ == "__main__":
    unittest.main()
