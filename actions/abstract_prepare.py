from abc import ABC
from typing import Collection, Iterator
from pathlib import Path
import logging

from models import Config, ExistingFilePolicy, LinkType, LockFile, NodeRef
from providers import ExistingFilesCollector, PlannedFilesCollector
from lib.file_node import FileNode
from errors import PrefixError

# @visibility: private
logger = logging.getLogger(__name__)


class AbstractPrepareAction(ABC):
    """Common prepare-phase logic shared by PrepareAction and ReverseAction.

    Both compute a target link state the same way: scan planned and existing
    files, merge/fold them, and diff the result against the lockfile.
    Subclasses only decide how module paths are chosen and which existing files
    count (via ``collect_existing_files``).
    """

    existing_file_policy: ExistingFilePolicy

    target_dir: Path

    lockfile: LockFile

    source_dir: Path

    module_paths: list[Path]

    def __init__(
        self,
        config: Config,
        lockfile: LockFile,
        module_paths: list[Path],
    ) -> None:
        self.existing_file_policy = config.existing_file_policy
        self.target_dir = config.target_dir
        self.lockfile = lockfile
        self.source_dir = config.source_dir
        self.module_paths = module_paths

    def get_target_state(self, strict: bool = False) -> LockFile:
        planned = PlannedFilesCollector(self.module_paths).collect_planned_files(strict)
        existing = self.collect_existing_files(strict)

        target_state = LockFile()
        for node in self.iter_target_nodes(existing, planned):
            source = self.source_dir.joinpath(node.module_name, *node.parts)
            if source.exists():
                target_state.add(node.parts, node)
                continue

            logger.info("Source %s no longer exists, dropping link", node.strpath)

        return target_state

    def collect_existing_files(self, strict: bool = False) -> Collection[NodeRef]:
        return ExistingFilesCollector(
            self.target_dir, self.module_paths, self.lockfile
        ).collect_existing_files(strict)

    def iter_target_nodes(
        self,
        existing_files: Collection[NodeRef],
        planned_files: Collection[NodeRef],
    ) -> Iterator[NodeRef]:
        tree = FileNode.create_root()
        for node in existing_files:
            tree.insert(node.parts, node.file_type, node.module_name)

        conflict_count = 0
        for node in planned_files:
            try:
                tree.insert(node.parts, node.file_type, node.module_name)
            except PrefixError as err:
                existing_node = err.node

                if existing_node.file_type == LinkType.SYMLINK:
                    # For symlinks under the app's management,
                    # overwriting target module is enough
                    if existing_node.module_name != node.module_name:
                        tree_node = tree.find(node.parts)
                        tree_node.module_name = node.module_name

                    continue

                assert existing_node.file_type == LinkType.FILE
                logger.warning(
                    "file %s already exists as an actual file in the target directory",
                    existing_node,
                )

                # Remove existing file and link to module
                if self.existing_file_policy == ExistingFilePolicy.OVERWRITE:
                    tree_node = tree.find(node.parts)
                    tree_node.file_type = node.file_type
                    tree_node.module_name = node.module_name
                    continue

                conflict_count += 1

        if conflict_count > 0 and self.existing_file_policy == ExistingFilePolicy.ERROR:
            raise ValueError(
                f"Detected {conflict_count} conflicts between target and source files"
            )

        return (
            leaf
            for leaf in tree.squash().iterleaves()
            if leaf.file_type == LinkType.SYMLINK
        )

    def log_target_state(self, strict: bool = False) -> None:
        target_state = self.get_target_state(strict)

        for node in self.lockfile.values():
            if target_state.get(node.parts) != node:
                logger.info("<%s> D:%s", node.module_name, node.strpath)

        for node in target_state.values():
            if self.lockfile.get(node.parts) != node:
                logger.info("<%s> L:%s", node.module_name, node.strpath)


__all__ = ["AbstractPrepareAction"]
