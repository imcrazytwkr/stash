from collections import defaultdict
from typing import Optional
from pathlib import Path
import logging
import json

from models import Action, Config, ExistingFilePolicy, Link, LinkType
from lib.file_node import FileNode, PrefixError
from lib.paths import iterate_files

# @visibility: private
logger = logging.getLogger(__name__)


class ApplyAction:

    config: Config

    existing_links: dict[str, list[Link]]

    existing_files: list[Path]

    planned_files: dict[Path, str]

    def __init__(self, config: Config):
        assert config.action == Action.APPLY
        self.config = config

        self.existing_links = read_lockfile(self.config.lockfile)
        self.existing_files = []
        self.planned_files = {}

    def plan(self: ApplyAction, strict: bool = False) -> dict[Path, str]:
        self.check_lockfile(strict)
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
                assert isinstance(existing, FileNode)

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

    def check_lockfile(self: ApplyAction, strict: bool = False) -> None:
        # Buffering keys into a tuple so that we can safely modify the dict in-place
        for module_name in tuple(self.existing_links.keys()):
            module_dir = self.config.source_dir.joinpath(module_name)
            if not module_dir.is_dir():
                if strict:
                    raise ValueError(f"Module {module_name} does not exist")

                logger.warning(
                    "Module %s does not exist, removed from lockfile buffer",
                    module_name,
                )
                del self.existing_links[module_name]
                continue

            error_count = 0

            for link in self.existing_links[module_name]:
                if link.link_path != link.target_path:
                    # This should not be the case but I've left it as an option for manual fixes
                    logger.warning(
                        "Link %s has a target path %s relative to module %s",
                        link.link_path,
                        link.target_path,
                        module_name,
                    )

                # It may be confusing: for symlink, source and target are reversed
                source = module_dir.joinpath(link.target_path)
                match link.target_type:
                    case LinkType.DIR:
                        if not source.is_dir():
                            logger.error(
                                "Invalid lockfile contents: source directory %s is not a directory",
                                source.relative_to(self.config.source_dir),
                            )
                            error_count += 1
                            continue
                    case LinkType.FILE:
                        if not source.is_file():
                            logger.error(
                                "Invalid lockfile contents: source file %s is not a file",
                                source.relative_to(self.config.source_dir),
                            )
                            error_count += 1
                            continue
                    case LinkType.SYMLINK:
                        if not source.is_symlink():
                            logger.error(
                                "Invalid lockfile contents: source symlink %s is not a symlink",
                                source.relative_to(self.config.source_dir),
                            )
                            error_count += 1
                            continue

                target = self.config.target_dir.joinpath(link.link_path)
                if not target.is_symlink():
                    logger.error(
                        "Invalid lockfile contents: existing source %s is not a symlink",
                        link.link_path,
                    )
                    error_count += 1
                    continue

                if not target.resolve().is_relative_to(module_dir):
                    logger.error(
                        "Invalid lockfile contents: existing source %s is not relative to module %s",
                        link.link_path,  # same as `target.relative_to(self.config.target_dir)`
                        module_name,
                    )
                    error_count += 1
                    continue

        if error_count > 0:
            raise ValueError(
                f"Detected {error_count} errors while parsing lockfile. Please check and fix them"
            )

    def get_module_paths(self: ApplyAction) -> list[Path]:
        module_paths = [
            self.config.source_dir.joinpath(module_name)
            for module_name in self.existing_links.keys()
        ]

        for module_dir in self.config.modules:
            # Candidate for re-application
            if module_dir.name in self.existing_links:
                continue

            module_paths.append(module_dir)

        return module_paths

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

        self.planned_files = {p: m[0] for p, m in planned.items()}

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


# @visibility: private
def read_lockfile(lockfile: Path) -> dict[str, list[Link]]:
    if not lockfile.exists():
        return {}

    assert lockfile.is_file()

    with open(lockfile) as infile:
        payload = json.load(infile)

    assert isinstance(payload, dict)

    # deserialize_link(link, target)
    return {
        module_name: [Link.from_pair(link, target) for link, target in module.items()]
        for module_name, module in payload.items()
    }


def is_symlink_outside(path: Path, root: Path) -> bool:
    if not path.is_symlink():
        return False

    try:
        target = path.resolve(strict=True)
    except:
        logger.warning("Symlink %s could not be resolved", path)
        # Skipping this thing
        return True

    return not path.is_relative_to(root)


# @visibility: private
# def deserialize_link(link_path_str: str, target_payload: str) -> Link:
#     target_type_str, target_path_str = target_payload.split(":", 1)
#     return Link(
#         link_path=Path(link_path_str),
#         target_path=Path(target_path_str),
#         target_type=LinkType[target_type_str],
#     )

__all__ = ["ApplyAction"]
