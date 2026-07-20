"""CLI / argument-parsing tests (plan_tests.md §3.1).

Pins the behaviour of the argparse layer (``lib.args.parse_options``) and the
``Config`` validation that is reachable from the command line. Cases that
argparse rejects exit before a ``Config`` is built; the rest construct a real
``Config`` against a throwaway source/target tree.
"""

import contextlib
import io
import unittest

from lib.args import parse_options
from models import Action, ExistingFilePolicy

from tests.helpers import stash_env


class ArgParseErrorTest(unittest.TestCase):
    """Behaviour argparse rejects by exiting (code 2) before Config is built."""

    def test_help_exits_zero(self):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            with self.assertRaises(SystemExit) as ctx:
                parse_options(["-h"])
        self.assertEqual(ctx.exception.code, 0)
        self.assertIn("usage", buf.getvalue().lower())

    def test_action_flags_are_mutually_exclusive(self):
        for argv in (["-A", "-P", "m1"], ["-P", "-R", "m1"], ["-A", "-R", "m1"]):
            with contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as ctx:
                    parse_options(argv)
            self.assertEqual(ctx.exception.code, 2, argv)

    def test_at_least_one_module_is_required(self):
        with contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit) as ctx:
                parse_options([])
        self.assertEqual(ctx.exception.code, 2)

    def test_unknown_existing_policy_rejected(self):
        with contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit) as ctx:
                parse_options(["--existing", "BOGUS", "m1"])
        self.assertEqual(ctx.exception.code, 2)


class ArgsToConfigTest(unittest.TestCase):
    """Parsing succeeds and a Config with the expected fields is produced."""

    def _conf(self, source, target, *argv):
        return parse_options(["-s", str(source), "-t", str(target), *argv])

    def test_action_flags_map_to_actions(self):
        with stash_env() as (source, target):
            for flag, expected in (
                ("-A", Action.APPLY),
                ("-P", Action.PREPARE),
                ("-R", Action.REVERSE),
            ):
                cfg = self._conf(source, target, flag, "m1")
                self.assertEqual(cfg.action, expected, flag)

    def test_no_action_defaults_to_apply(self):
        with stash_env() as (source, target):
            cfg = self._conf(source, target, "m1")
            self.assertEqual(cfg.action, Action.APPLY)

    def test_prepare_implies_dry_run(self):
        with stash_env() as (source, target):
            cfg = self._conf(source, target, "-P", "m1")
            self.assertEqual(cfg.action, Action.PREPARE)
            self.assertTrue(cfg.dry_run)

    def test_dry_run_apply_collapses_to_prepare(self):
        # README: "-P ... same as -An"
        with stash_env() as (source, target):
            cfg = self._conf(source, target, "-A", "-n", "m1")
            self.assertEqual(cfg.action, Action.PREPARE)
            self.assertTrue(cfg.dry_run)

    def test_verbose_count_clamps_to_max(self):
        with stash_env() as (source, target):
            self.assertEqual(self._conf(source, target, "-v", "m1").verbosity, 1)
            self.assertEqual(self._conf(source, target, "-vv", "m1").verbosity, 2)
            self.assertEqual(self._conf(source, target, "-vvvv", "m1").verbosity, 2)

    def test_existing_policy_accepted_via_both_flags(self):
        with stash_env() as (source, target):
            for flag in ("--existing", "--existing-file-policy"):
                for policy in ExistingFilePolicy:
                    cfg = self._conf(source, target, flag, str(policy), "m1")
                    self.assertIs(cfg.existing_file_policy, policy)

    def test_existing_policy_defaults_to_error(self):
        with stash_env() as (source, target):
            cfg = self._conf(source, target, "m1")
            self.assertIs(cfg.existing_file_policy, ExistingFilePolicy.ERROR)

    def test_lockfile_default_is_inside_source(self):
        with stash_env() as (source, target):
            cfg = self._conf(source, target, "m1")
            self.assertEqual(cfg.lockfile, source / "Linkfile.lock")

    def test_lockfile_override(self):
        with stash_env() as (source, target):
            custom = source / "custom.lock"
            cfg = self._conf(source, target, "-l", str(custom), "m1")
            self.assertEqual(cfg.lockfile, custom.resolve())

    def test_duplicate_modules_are_deduplicated(self):
        with stash_env() as (source, target):
            cfg = self._conf(source, target, "-A", "m1", "m1", "m1")
            self.assertEqual([m.name for m in cfg.modules], ["m1"])

    def test_nonexistent_source_dir_rejected(self):
        with stash_env() as (source, target):
            with self.assertRaises(TypeError):
                parse_options(["-s", str(source / "missing"), "-t", str(target), "m1"])

    def test_nonexistent_target_dir_rejected(self):
        with stash_env() as (source, target):
            with self.assertRaises(TypeError):
                parse_options(["-s", str(source), "-t", str(target / "missing"), "m1"])

    def test_unknown_module_rejected(self):
        with stash_env() as (source, target):
            with self.assertRaises(ValueError):
                self._conf(source, target, "-A", "ghost")


if __name__ == "__main__":
    unittest.main()
