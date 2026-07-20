from typing import Collection
import logging

from models import Config, LockFile, NodeRef
from actions.abstract_prepare import AbstractPrepareAction

# @visibility: private
logger = logging.getLogger(__name__)


class ReverseAction(AbstractPrepareAction):
    """Prepare phase for a revert: module paths are the modules that will
    *remain* applied."""

    modules_to_retain: frozenset[str]

    def __init__(self, config: Config, lockfile: LockFile) -> None:
        module_names = set(lockfile.module_names())
        for module_name in config.modules:
            try:
                module_names.remove(module_name)
            except KeyError:
                logger.warning(
                    "Requested module %s is not currently applied, skipping",
                    module_name,
                )

        self.modules_to_retain = frozenset(module_names)
        super().__init__(
            config,
            lockfile,
            [config.resolve_module(m) for m in sorted(module_names)],
        )

    def collect_existing_files(self, strict: bool = False) -> Collection[NodeRef]:
        # Keep only links belonging to modules that will still be applied
        # after the revert; remove_nodes deletes the rest because they are in
        # the lockfile but not in target_state.
        return [
            node
            for node in super().collect_existing_files(strict)
            if node.module_name is None or node.module_name in self.modules_to_retain
        ]


__all__ = ["ReverseAction"]
