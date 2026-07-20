"""Smoke tests for stash.

The single most important test in the suite: if this does not pass, nothing
else will. It verifies that the package imports cleanly -- catching the
import-time errors listed in plan_tests.md section 0 -- and that the CLI
entrypoint is wired up.

Run from the project root:

    python3 -m unittest discover -s tests -t .
    python3 -m unittest tests.test_smoke
"""

import contextlib
import io
import sys
import unittest
from pathlib import Path

# stash.py and its packages (actions/, models/, providers/, lib/, errors/)
# live in the project root, one level above tests/. Put it on sys.path so the
# test runs no matter where the runner is invoked from.
_PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

# This import transitively loads every submodule (actions, models, providers,
# lib, errors), so it is itself the core smoke check.
import stash  # noqa: E402


class SmokeTest(unittest.TestCase):
    """Minimal "does it even run" checks."""

    def test_main_entrypoint_exists(self):
        # `import stash` above is the real import check; this pins the
        # documented public entrypoint.
        self.assertTrue(callable(stash.main))

    def test_help_flag_exits_zero(self):
        # `stash -h` must print usage to stdout and exit 0.
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            with self.assertRaises(SystemExit) as ctx:
                stash.main(["-h"])

        self.assertEqual(ctx.exception.code, 0)
        self.assertIn("usage", buf.getvalue().lower())


if __name__ == "__main__":
    unittest.main()
