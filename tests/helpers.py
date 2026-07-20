"""Shared fixtures for the stash test suite.

Every test builds its source/target tree under a TemporaryDirectory and
passes explicit ``-s``/``-t`` paths. Nothing ever touches the real $HOME.
"""

import contextlib
import json
import logging
import os
import tempfile
from pathlib import Path


@contextlib.contextmanager
def stash_env(*modules: str):
    """Yield ``(source, target)`` Paths inside a temp directory.

    The source directory is pre-populated with the requested module
    subdirectories (default: a single empty module ``m1``) so that a
    ``Config`` can be constructed without per-test boilerplate.
    """
    with tempfile.TemporaryDirectory() as tmp:
        source = Path(tmp) / "source"
        target = Path(tmp) / "target"
        source.mkdir()
        target.mkdir()
        for name in modules or ("m1",):
            (source / name).mkdir()
        yield source, target


def make_file(root: Path, *relpath: str, content: str = "") -> Path:
    """Create ``root/<relpath>`` (and any parent dirs) with the given content."""
    path = Path(root, *relpath)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content)
    return path


def assert_rel_symlink(testcase, link: Path, target: Path) -> None:
    """Assert ``link`` is a *relative* symlink resolving to ``target``."""
    testcase.assertTrue(link.is_symlink(), f"{link} is not a symlink")
    testcase.assertFalse(
        os.path.isabs(os.readlink(link)), f"{link} is not a relative symlink"
    )
    testcase.assertEqual(link.resolve(), target.resolve())


def read_lockfile(source: Path) -> dict:
    """Read and return the JSON lockfile stored inside ``source``."""
    with open(source / "Linkfile.lock") as infile:
        return json.load(infile)


def write_lockfile(source: Path, data: dict) -> None:
    """Overwrite the lockfile inside ``source`` with the given JSON mapping."""
    with open(source / "Linkfile.lock", "w") as outfile:
        json.dump(data, outfile)


@contextlib.contextmanager
def capture_logs(logger_name: str):
    """Capture formatted messages emitted by ``logger_name`` into a list.

    Unlike ``assertLogs`` this does not require at least one record, which
    makes it suitable for asserting that *nothing* was logged.
    """
    logger = logging.getLogger(logger_name)
    messages: list[str] = []
    handler = logging.Handler()
    handler.emit = lambda record: messages.append(record.getMessage())
    previous_level = logger.level
    logger.addHandler(handler)
    logger.setLevel(logging.DEBUG)
    try:
        yield messages
    finally:
        logger.removeHandler(handler)
        logger.setLevel(previous_level)
