"""Shared fixtures for the stash test suite.

Every test builds its source/target tree under a TemporaryDirectory and
passes explicit ``-s``/``-t`` paths. Nothing ever touches the real $HOME.
"""

import contextlib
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
