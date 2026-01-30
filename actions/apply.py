from typing import Iterator, Optional
from collections import defaultdict
from pathlib import Path
import logging
import json

from models import Action, Config, ExistingFilePolicy, LinkType, LockFile
from lib.paths import iterate_files, is_symlink_target_outside
from lib.file_node import FileNode, PrefixError

# @visibility: private
logger = logging.getLogger(__name__)


class ApplyAction:

    config: Config

    lockfile: LockFile

    existing_files: list[Path]

    planned_files: dict[Path, str]

    def __init__(self, config: Config, lockfile: LockFile):
        assert config.action == Action.APPLY
        self.config = config
        self.lockfile = lockfile

        self.existing_files = []
        self.planned_files = {}

    def plan(self: ApplyAction) -> dict[Path, str]:
        self.collect_planned_files()
        self.collect_existing_files()

        tree = FileNode.create_root()

        for existing in self.existing_files:
            tree.insert(existing.parts)

        conflicts_count = 0
        for planned in self.planned_files.keys():
            try:
                tree.insert(planned.parts, LinkType.SYMLINK)
            except PrefixError as err:
                existing = err.node

                assert existing.file_type == LinkType.FILE
                logger.warning(
                    "file %s already exists as an actual file in the target directory",
                    existing,
                )

                # Force-link removing existing file
                if self.config.existing_file_policy == ExistingFilePolicy.OVERWRITE:
                    existing.file_type = LinkType.SYMLINK
                    existing.module_name = self.planned_files[planned]

                conflicts_count += 1

        if (
            conflicts_count > 0
            and self.config.existing_file_policy == ExistingFilePolicy.ERROR
        ):
            raise ValueError(
                f"Detected {conflicts_count} conflicts between target and source files"
            )

        return {
            Path(*n.prefix): n.module_name
            for n in tree.iterleaves()
            if n.file_type == LinkType.SYMLINK
        }

    def get_module_paths(self: ApplyAction) -> list[Path]:
        modules = {module.name: module_path for module in self.config.modules}
        for module_name in self.lockfile.module_names():
            if module_name in modules:
                continue

            modules[module_name] = self.config.source_dir.joinpath(module_name)

        return modules.values()

    def collect_existing_files(self: ApplyAction) -> None:
        high_level_dirs = frozenset(
            dirpath
            for module in self.get_module_paths()
            for dirpath in module.iterdir()
            if dirpath.is_dir()
        )

        self.existing_files.clear()

        for dirpath in self.config.target_dir.iterdir():
            if self.is_managed_symlink(dirpath):
                # Symlinks to source/stash tree are ignored
                continue

            if not dirpath.is_dir():
                # Treating all file-like objects and symlinks outside
                # source/stash tree as files
                self.existing_files.append(dirpath.relative_to(self.config.target_dir))
                continue

            if not dirpath in high_level_dirs:
                # We don't need to care about Directories outside
                # the source/stash tree
                continue

            for filepath in iterate_files(dirpath):
                if self.is_managed_symlink(filepath):
                    continue

                self.existing_files.append(filepath.relative_to(self.config.target_dir))

    def collect_planned_files(self: ApplyAction) -> None:
        planned: dict[Path, list[str]] = defaultdict(prefix)

        for module in self.get_module_paths():
            for filepath in iterate_files(module):
                relative_path = filepath.relative_to(module)

                if is_symlink_outside(filepath, module):
                    logger.error(
                        "Source symlink %s is not contained to module %s, it will not be applied",
                        relative_path,
                        module.name,
                    )
                    continue

                # Symlinks within module are allowed
                planned[relative_path].append(module.name)

        duplicate_count = 0
        self.planned_files.clear()
        for relative_path, modules in planned.items():
            module_count = len(modules)
            if module_count == 1:
                self.planned_files[relative_path] = modules[0]
                continue

            duplicate_count += 1
            logger.error(
                "File %s is present in %d modules: %s",
                relative_path,
                module_count,
                ", ".join(sorted(modules)),
            )

        if duplicate_count > 0:
            raise ValueError(
                f"{duplicate_count} files in requested modules have duplicates"
            )

    def is_managed_symlink(self: ApplyAction, link_path: Path) -> bool:
        if not link_path.is_symlink():
            return False

        try:
            module_name = (
                link_path.resolve().relative_to(self.config.source_dir).parts[0]
            )
        except ValueError:
            # Link target is not relative to source/stash dir
            return False

        if module_name in self.existing_links:
            return True

        return self.config.contains_module(module_name)


__all__ = ["ApplyAction"]
