from pathlib import Path
import logging

from models import Config, LinkType, LockFile

# @visibility: private
logger = logging.getLogger(__name__)


class ReverseAction:

    target_dir: Path

    lockfile: LockFile

    modules_to_remove: frozenset[str]

    def __init__(self, config: Config, lockfile: LockFile) -> None:
        self.lockfile = lockfile
        self.modules_to_remove = get_module_paths(config, lockfile)

    def get_target_state(self) -> LockFile:
        target_state = LockFile()

        for node in self.lockfile.values():
            if node.module_name not in self.modules_to_remove:
                target_state.add(node.parts, node)

        return target_state

    def log_deletions(self) -> None:
        for node in self.lockfile.values():
            assert node.file_type == LinkType.SYMLINK

            if node.module_name in self.modules_to_remove:
                logger.info("<%s> D:%s", node.module_name, node.strpath)


# @visibility: private
def get_module_paths(config: Config, lockfile: LockFile) -> frozenset[str]:
    existing_modules = frozenset(lockfile.module_names())

    result: list[str] = []
    for module_path in config.modules:
        module_name = module_path.name
        if not module_name in existing_modules:
            logger.warning(
                "Requested module %s is not currently applied, skipping", module_name
            )
            continue

        result.append(module_name)

    return frozenset(result)


__all__ = ["ReverseAction"]
