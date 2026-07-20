from typing import Collection
from collections import defaultdict
from pathlib import Path
import logging

from lib.paths import as_string, is_symlink_target_outside, iterate_files
from models import NodeRef

# @visibility: private
logger = logging.getLogger(__name__)


class PlannedFilesCollector:

    module_paths: list[Path]

    def __init__(self, module_paths: list[str]) -> None:
        self.module_paths = module_paths

    def collect_planned_files(self, strict: bool = False) -> list[NodeRef]:
        planned: dict[str, list[str]] = defaultdict(list)
        outside_links: list[NodeRef] = []

        for module in self.module_paths:
            for filepath in iterate_files(module):
                relative_path = filepath.relative_to(module)

                if is_symlink_target_outside(filepath, module):
                    outside_links.append(NodeRef.for_link(relative_path, module.name))
                    continue

                # Symlinks within module are allowed
                planned[as_string(relative_path)].append(module.name)

        if len(outside_links) > 0:
            if strict:
                err_outside_links(outside_links)

            warn_outside_links(outside_links)

        planned_files: list[NodeRef] = []
        duplicate_count = 0

        for relative_path, modules in planned.items():
            module_count = len(modules)
            if module_count == 1:
                planned_files.append(NodeRef.for_link(relative_path, modules[0]))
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
                f"{duplicate_count} files are present in multiple modules, please check the logs above"
            )

        return planned_files


# @visibility: private
def err_outside_links(outside_links: Collection[NodeRef]) -> None:
    err_count = len(outside_links)
    if err_count == 1:
        node = next(iter(outside_links))
        raise ValueError(
            f"Detected symlink {node.strpath} that points outside module {node.module_name}"
        )

    for node in outside_links:
        logger.error(
            "Source symlink %s is not contained to module %s",
            node.strpath,
            node.module_name,
        )

    raise ValueError(
        f"Detected {err_count} symlinks pointing outside their modules, please check the logs above"
    )


# @visibility: private
def warn_outside_links(outside_links: Collection[NodeRef]) -> None:
    for node in outside_links:
        logger.warning(
            "Source symlink %s is not contained to module %s and will not be applied",
            node.strpath,
            node.module_name,
        )


__all__ = ["PlannedFilesProvider"]
