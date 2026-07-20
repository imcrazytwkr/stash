from typing import Collection, Iterator
from pathlib import Path
import logging

from models import Config, ExistingFilePolicy, LinkType, LockFile, NodeRef
from providers import ExistingFilesCollector, PlannedFilesCollector
from lib.file_node import FileNode
from errors import PrefixError

# @visibility: private
logger = logging.getLogger(__name__)


class PrepareAction:

    existing_file_policy: ExistingFilePolicy

    target_dir: Path

    lockfile: LockFile

    module_paths: list[Path]

    def __init__(self, config: Config, lockfile: LockFile) -> None:
        self.existing_file_policy = config.existing_file_policy
        self.target_dir = config.target_dir
        self.lockfile = lockfile
        self.module_paths = get_module_paths(config, lockfile)

    def log_target_state(self, strict: bool = False) -> None:
        target_state = self.get_target_state()
        self.log_deletions(target_state)
        self.log_links(target_state)

    def log_deletions(self, target_state: LockFile) -> None:
        for node in self.lockfile.values():
            assert node.file_type == LinkType.SYMLINK

            linked = target_state.get(node.parts)
            if linked != node:
                assert linked.file_type == LinkType.SYMLINK
                logger.info("<%s> D:%s", node.module_name, node.strpath)

    def log_links(self, target_state: LockFile) -> None:
        for node in target_state.values():
            assert node.file_type == LinkType.SYMLINK

            existing = self.lockfile.get(node.parts)
            if existing != node:
                assert existing.file_type == LinkType.SYMLINK
                logger.info("<%s> L:%s", node.module_name, node.strpath)

    def get_target_state(self, strict: bool = False) -> LockFile:
        planned_files_collector = PlannedFilesCollector(self.module_paths)
        existing_files_collector = ExistingFilesCollector(
            self.target_dir, self.module_paths, self.lockfile
        )

        target_state = LockFile()
        for node in self.iter_target_nodes(
            existing_files_collector.collect_existing_files(strict),
            planned_files_collector.collect_planned_files(strict),
        ):
            target_state.add(node.parts, node)

        return target_state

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


# @visibility: private
def get_module_paths(config: Config, lockfile: LockFile) -> list[Path]:
    modules = {module.name: module for module in config.modules}
    for module_name in lockfile.module_names():
        if module_name in modules:
            continue

        modules[module_name] = config.source_dir.joinpath(module_name)

    return list(modules.values())


__all__ = ["PrepareAction"]
