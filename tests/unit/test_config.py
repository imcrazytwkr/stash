"""Unit tests for models.config normalisation (plan_tests.md §4.4).

Exercises the ``normalize_*`` helpers, ``get_logging_level`` and direct
``Config`` validation, independent of argparse.
"""

import logging
import unittest
from pathlib import Path

from models import Action, ExistingFilePolicy
from models.config import (
    MAX_VERBOSITY,
    Config,
    normalize_action,
    normalize_existing_file_policy,
    normalize_to_path,
    normalize_verbosity,
)

from tests.helpers import stash_env


class NormalizeActionTest(unittest.TestCase):
    def test_none_defaults_to_apply(self):
        self.assertIs(normalize_action(None), Action.APPLY)

    def test_empty_string_defaults_to_apply(self):
        self.assertIs(normalize_action(""), Action.APPLY)

    def test_string_is_uppercased(self):
        self.assertIs(normalize_action("apply"), Action.APPLY)
        self.assertIs(normalize_action("Reverse"), Action.REVERSE)

    def test_enum_passthrough(self):
        self.assertIs(normalize_action(Action.PREPARE), Action.PREPARE)


class NormalizeVerbosityTest(unittest.TestCase):
    def test_none_defaults_to_zero(self):
        self.assertEqual(normalize_verbosity(None), 0)

    def test_pass_through_within_range(self):
        self.assertEqual(normalize_verbosity(0), 0)
        self.assertEqual(normalize_verbosity(1), 1)
        self.assertEqual(normalize_verbosity(2), 2)

    def test_clamps_to_max(self):
        self.assertEqual(MAX_VERBOSITY, 2)
        self.assertEqual(normalize_verbosity(99), MAX_VERBOSITY)

    def test_negative_rejected(self):
        with self.assertRaises(AssertionError):
            normalize_verbosity(-1)


class NormalizeExistingFilePolicyTest(unittest.TestCase):
    def test_none_defaults_to_error(self):
        self.assertIs(normalize_existing_file_policy(None), ExistingFilePolicy.ERROR)

    def test_empty_defaults_to_error(self):
        self.assertIs(normalize_existing_file_policy(""), ExistingFilePolicy.ERROR)

    def test_enum_passthrough(self):
        for policy in ExistingFilePolicy:
            self.assertIs(normalize_existing_file_policy(policy), policy)

    def test_string_case_insensitive(self):
        self.assertIs(normalize_existing_file_policy("keep"), ExistingFilePolicy.KEEP)
        self.assertIs(
            normalize_existing_file_policy("OVERWRITE"),
            ExistingFilePolicy.OVERWRITE,
        )

    def test_garbage_rejected(self):
        with self.assertRaises(ValueError):
            normalize_existing_file_policy("nope")


class NormalizeToPathTest(unittest.TestCase):
    def test_none_returns_default(self):
        default = Path("/some/default")
        self.assertEqual(normalize_to_path(None, default), default)

    def test_empty_string_returns_default(self):
        default = Path("/some/default")
        self.assertEqual(normalize_to_path("", default), default)

    def test_string_is_resolved(self):
        result = normalize_to_path("/tmp", Path("/some/default"))
        self.assertEqual(result, Path("/tmp").resolve())

    def test_path_is_resolved(self):
        result = normalize_to_path(Path("/tmp"), Path("/some/default"))
        self.assertEqual(result, Path("/tmp").resolve())


class LoggingLevelTest(unittest.TestCase):
    def _config(self, verbosity):
        with stash_env() as (source, target):
            return Config(
                action=Action.APPLY,
                verbosity=verbosity,
                source_dir=str(source),
                target_dir=str(target),
                modules=["m1"],
            )

    def test_levels_map_to_standard_logging(self):
        cases = {0: logging.WARNING, 1: logging.INFO, 2: logging.DEBUG}
        for verbosity, expected in cases.items():
            cfg = self._config(verbosity)
            self.assertEqual(cfg.get_logging_level(), expected, verbosity)


class ConfigValidationTest(unittest.TestCase):
    def test_bad_source_dir_raises_type_error(self):
        with stash_env() as (source, target):
            with self.assertRaises(TypeError):
                Config(
                    source_dir=str(source / "missing"),
                    target_dir=str(target),
                    modules=["m1"],
                )

    def test_bad_target_dir_raises_type_error(self):
        with stash_env() as (source, target):
            with self.assertRaises(TypeError):
                Config(
                    source_dir=str(source),
                    target_dir=str(target / "missing"),
                    modules=["m1"],
                )

    def test_modules_are_stored_as_unvalidated_names(self):
        with stash_env() as (source, target):
            # "ghost" is not a directory; Config records module names as-is
            # without resolving or validating them.
            cfg = Config(
                source_dir=str(source),
                target_dir=str(target),
                modules=["ghost", "m1", "ghost"],
            )
            self.assertEqual(cfg.modules, ["ghost", "m1"])

    def test_duplicate_modules_deduplicated(self):
        with stash_env() as (source, target):
            cfg = Config(
                source_dir=str(source),
                target_dir=str(target),
                modules=["m1", "m1"],
            )
            self.assertEqual(cfg.modules, ["m1"])

    def test_default_lockfile_location(self):
        with stash_env() as (source, target):
            cfg = Config(
                source_dir=str(source),
                target_dir=str(target),
                modules=["m1"],
            )
            self.assertEqual(cfg.lockfile, source / "Linkfile.lock")


class ResolveModuleTest(unittest.TestCase):
    def test_resolve_module_returns_path_for_existing_dir(self):
        with stash_env() as (source, target):
            cfg = Config(
                source_dir=str(source),
                target_dir=str(target),
                modules=["m1"],
            )
            resolved = cfg.resolve_module("m1")
            self.assertEqual(resolved, cfg.source_dir / "m1")
            self.assertTrue(resolved.is_dir())

    def test_resolve_module_rejects_missing_module(self):
        with stash_env() as (source, target):
            cfg = Config(
                source_dir=str(source),
                target_dir=str(target),
                modules=["m1"],
            )
            with self.assertRaises(ValueError):
                cfg.resolve_module("ghost")


if __name__ == "__main__":
    unittest.main()
