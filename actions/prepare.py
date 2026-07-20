from pathlib import Path

from models import Config, LockFile
from actions.abstract_prepare import AbstractPrepareAction


class PrepareAction(AbstractPrepareAction):
    """Prepare phase for an apply: module paths are every requested module plus
    every module already recorded in the lockfile (the implicit restow)."""

    def __init__(self, config: Config, lockfile: LockFile) -> None:
        module_names = set(config.modules)
        module_names.update(lockfile.module_names())

        super().__init__(
            config,
            lockfile,
            [config.resolve_module(m) for m in sorted(module_names)],
        )


__all__ = ["PrepareAction"]
