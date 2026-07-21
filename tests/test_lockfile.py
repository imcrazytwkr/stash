"""Lockfile provider tests (plan_tests.md §3.6).

Pins the on-disk lockfile behaviour of ``LockFileProvider``:

  * round-trip -- ``apply`` writes a lockfile a fresh ``-P`` reads back as a
    no-diff state;
  * a module referenced by the lockfile but missing on disk is an error in
    strict mode (``stash``'s default) and is warned-and-dropped otherwise;
  * a lockfile entry whose target is no longer a symlink is rejected on read;
  * ``put`` of an empty lockfile removes the file;
  * ``put`` serialises deterministically (sorted keys + sorted entries);
  * a source symlink that escapes its module is rejected on lockfile read.
"""

import unittest
from pathlib import Path

import stash
from lib.args import parse_options
from models import LockFile, NodeRef
from providers import LockFileProvider

from tests.helpers import (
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

    def test_strict_get_raises_on_missing_module(self):
        with stash_env() as (source, target):
            make_file(source, "m1", "f1")
            apply(source, target, "m1")
            # inject a module that does not exist on disk
            lock = read_lockfile(source)
            lock["ghost"] = ["SYMLINK:f1"]
            write_lockfile(source, lock)

            with self.assertRaises(ValueError) as ctx:
                stash.main(["-P", "-s", str(source), "-t", str(target), "m1"])

            self.assertIn("non-existent module", str(ctx.exception).lower())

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

    def test_invalid_target_rejected_on_read(self):
        with stash_env() as (source, target):
            make_file(source, "m1", "f1")
            apply(source, target, "m1")
            (target / "f1").unlink()  # break the managed symlink

            with self.assertRaises(ValueError) as ctx:
                stash.main(["-P", "-s", str(source), "-t", str(target), "m1"])

            self.assertIn("errors while parsing", str(ctx.exception).lower())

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

    def test_lockfile_rejects_source_symlink_escaping_module(self):
        with stash_env() as (source, target):
            make_file(source, "m1", "link")  # regular file
            apply(source, target, "m1")  # lockfile: {m1: [SYMLINK:link]}

            # mutate the source: turn the regular file into a symlink that
            # escapes the module (can't happen via normal apply because
            # PlannedFilesCollector skips escaping symlinks, but the lockfile
            # validation must still catch it on re-read)
            (source / "m1" / "link").unlink()
            sibling = make_file(source, "sibling.txt")  # in source, outside m1
            (source / "m1" / "link").symlink_to(sibling)

            with self.assertRaises(ValueError):
                stash.main(["-P", "-s", str(source), "-t", str(target), "m1"])


if __name__ == "__main__":
    unittest.main()
