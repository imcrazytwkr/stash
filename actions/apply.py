from pathlib import Path
import logging

from models import Config, ExistingFilePolicy, LockFile
from lib.paths import unlink_recursively

# @visibility: private
logger = logging.getLogger(__name__)


class ApplyAction:

    existing_file_policy: ExistingFilePolicy

    source_dir: Path

    target_dir: Path

    source_state: LockFile

    target_state: LockFile

    def __init__(
        self,
        config: Config,
        source_state: LockFile,
        target_state: LockFile,
    ) -> None:
        self.existing_file_policy = config.existing_file_policy
        self.source_dir = config.source_dir
        self.target_dir = config.target_dir

        self.source_state = source_state
        self.target_state = target_state

    def apply_target_state(self, strict: bool = False) -> int:
        return self.remove_nodes(strict) + self.link_nodes(strict)

    def remove_nodes(self, strict: bool = False) -> int:
        remove_count = 0
        for node in self.source_state.values():
            linked = self.source_state.get(node.parts)

            # no need to check for None because None != any tuple
            if linked == node:
                continue

            self.target_dir.joinpath(*node.parts).unlink(missing_ok=not strict)
            remove_count += 1

        return remove_count

    def link_nodes(self, strict: bool = False) -> int:
        link_count = 0
        for node in self.target_state.values():
            existing = self.source_state.get(node.parts)

            # no need to check for None because None != any tuple
            if existing == node:
                continue

            link_target = self.source_dir.joinpath(node.module_name, *node.parts)
            assert link_target.exists()

            link_source = self.target_dir.joinpath(*node.parts)
            if link_source.exists():
                if link_source.is_symlink() and link_source.resolve() == link_target:
                    logger.info("Target %s already points to %s, skipping")
                    continue

                if strict or self.existing_file_policy == ExistingFilePolicy.ERROR:
                    raise ValueError(f"Target {link_target} already exists")

                if self.existing_file_policy == ExistingFilePolicy.KEEP:
                    logger.info("Target %s already exists, keeping as-is", link_source)
                    continue

                assert self.existing_file_policy == ExistingFilePolicy.OVERWRITE
                logger.warning("Overwriting target %s", link_source)
                unlink_recursively(link_source)

            link_source.parent.mkdir(parents=True, exist_ok=True)
            link_source.symlink_to(
                link_target.relative_to(link_source.parent, walk_up=True)
            )
            link_count += 1

        return link_count
