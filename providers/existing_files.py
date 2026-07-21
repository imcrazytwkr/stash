from typing import Iterable, Optional
from pathlib import Path

from lib.path_map import PathMap
from lib.paths import iterate_files
from models import NodeRef


class ExistingFilesCollector:

    target_dir: Path

    module_paths: list[Path, ...]

    managed_files: PathMap[NodeRef]

    # TODO: consider taking whole config as argument instead of just target
    def __init__(
        self,
        target_dir: Path,
        module_paths: list[Path],
        managed_files: PathMap[NodeRef],
    ) -> None:
        self.target_dir = target_dir
        self.module_paths = module_paths
        self.managed_files = managed_files

    def collect_existing_files(self, strict: bool = False) -> list[NodeRef]:
        high_level_dirs = frozenset(
            dirpath.name
            for module in self.module_paths
            for dirpath in module.iterdir()
            if dirpath.is_dir()
        )

        existing_files: list[NodeRef] = []
        for dirpath in self.target_dir.iterdir():
            if dirpath.is_symlink():
                symlink_node = self.resolve_symlink(dirpath, strict)
                if symlink_node is not None:
                    existing_files.append(symlink_node)
                    continue

                # Otherwise fall-through into next check

            if not dirpath.is_dir():
                # Treating all file-like objects and symlinks outside
                # source/stash tree as files
                existing_files.append(NodeRef.for_file(dirpath.name))
                continue

            if not dirpath.name in high_level_dirs:
                # We don't need to care about Directories outside
                # the source/stash tree
                continue

            for filepath in iterate_files(dirpath):
                if filepath.is_symlink():
                    symlink_node = self.resolve_symlink(filepath, strict)
                    if symlink_node is not None:
                        existing_files.append(symlink_node)
                        continue

                    # Otherwise fall-through since we treat user-provided
                    # symlink in a target dir outside module tree as file

                existing_files.append(self.resolve_file(filepath))

        return existing_files

    def resolve_file(self, path: Path) -> NodeRef:
        if not path.is_symlink():
            assert not path.is_dir()

        return NodeRef.for_file(path.relative_to(self.target_dir))

    def resolve_symlink(self, path: Path, strict: bool = False) -> Optional[NodeRef]:
        assert path.is_symlink()

        relative_path = path.relative_to(self.target_dir)

        # Explicitly mentioned in lockfile
        managed_node = self.managed_files.get(relative_path)
        if managed_node is not None:
            return managed_node

        # Node is not explicitly in lockfile
        if strict:
            return None

        # NOTE: NOT wrapped in try-except because broken
        # symlinks break the merging algorithm
        source_path = path.resolve(strict=True)
        for module_path in self.module_paths:
            if source_path.is_relative_to(module_path):
                return NodeRef.for_link(relative_path, module_path.name)

        return None
