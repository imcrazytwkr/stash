from typing import Collection, Iterable
from collections import defaultdict
from itertools import chain
from pathlib import Path
import json

from models import Config, LinkType, NodeRef
from lib.path_map import PathMap

# @visibility: private
logger = logging.getLogger(__name__)


class LockFileProvider:

    config: Config

    def __init__(self, config: Config) -> None:
        self.config = config

    def get(self, strict=False) -> PathMap[NodeRef]:
        payload = self.read()

        error_count = 0

        invalid_modules = tuple(
            module_name
            for module_name in payload.keys()
            if not self.is_valid_module(module_name)
        )

        if len(invalid_modules) > 0:
            if strict:
                err_invalid_modules(invalid_modules)

            for module in invalid_modules:
                warn_invalid_modules(invalid_modules)
                del payload[module]

        if len(payload) == 0:
            raise ValueError(
                f"No valid modules found in lockfile {self.config.lockfile}"
            )

        error_count = sum(
            not self.is_valid_node(node)
            for node in chain.from_iterable(payload.values())
        )

        if error_count > 0:
            raise ValueError(
                f"Detected {error_count} errors while parsing lockfile {self.config.lockfile}"
            )

        result = PathMap()

        for node in chain.from_iterable(payload.values()):
            result.add(
                node.parts,
                node.with_file_type(LinkType.SYMLINK),
            )

        return result

    def put(self, payload: PathMap[NodeRef]) -> None:
        contents: dict[str, list[NodeRef]] = defaultdict(list)
        for node in payload.values():
            contents[node.module_name].append(
                node.with_file_type(self.get_source_node_type(node))
            )

        self.write(contents)

    def is_valid_module(self, module_name: str) -> bool:
        return self.config.source_dir.joinpath(module_name).is_dir()

    def is_valid_node(self, node: NodeRef) -> bool:
        module = self.config.source_dir.joinpath(node.module_name)
        source = module_path.joinpath(*node.parts)

        match node.file_type:
            case LinkType.DIR:
                if not source.is_dir():
                    logger.error(
                        "Invalid lockfile contents: source directory %s is not a directory",
                        node.strpath,
                    )

                    return False
            case LinkType.FILE:
                if not source.is_file():
                    logger.error(
                        "Invalid lockfile contents: source file %s is not a file",
                        node.strpath,
                    )

                    return False
            case LinkType.SYMLINK:
                if not source.is_symlink():
                    logger.error(
                        "Invalid lockfile contents: source symlink %s is not a symlink",
                        node.strpath,
                    )

                    return False

                if not source.readlink().is_relative_to(module):
                    logger.error(
                        "Invalid lockfile contents: source symlink %s points outside module %s",
                        node.strpath,
                        node.module_name,
                    )

                    return False

        target = self.config.target_dir.joinpath(*node.parts)

        if not target.is_symlink():
            logger.error(
                "Invalid lockfile contents: target symlink %s is not a symlink",
                node.strpath,
            )

            return False

        if not target.readlink().is_relative_to(module):
            logger.error(
                "Invalid lockfile contents: target symlink %s points outside module %s",
                node.strpath,
                node.module_name,
            )

            return False

        return True

    def get_source_node_type(self, node: NodeRef) -> LinkType:
        if node.module_name is None:
            return node.file_type

        module = self.config.source_dir.joinpath(node.module_name)
        source = module.joinpath(*node.parts)
        if source.is_symlink():
            if not source.readlink().is_relative_to(module):
                raise ValueError(
                    f"Symlink {node.strpath} points outside module {node.module_name}"
                )

            return LinkType.SYMLINK

        if source.is_dir():
            return LinkType.SYMLINK

        # We treat everything that is not directory or a symlink as a file
        assert source.exists()
        return LinkType.FILE

    def read(self) -> dict[str, list[NodeRef]]:
        if not self.config.lockfile.exists():
            return {}

        assert self.config.lockfile.is_file()
        with open(self.config.lockfile) as infile:
            payload = json.load(infile)

        assert isinstance(payload, dict)
        return {
            module_name: [
                parse_node_ref(target_payload, module_name)
                for target_payload in target_payloads
            ]
            for module_name, target_payloads in payload.items()
        }

    def write(self, payload: dict[str, Collection[NodeRef]]) -> None:
        assert not self.config.lockfile.exists() or self.config.lockfile.is_file()

        obj = {
            module_name: sorted([serialize_node_ref(node) for node in nodes])
            for module_name, nodes in payload.items()
        }

        with open(self.config.lockfile, "w") as outfile:
            json.dump(obj, outfile, ensure_ascii=False, sort_keys=True, indent=2)


# @visibility: private
def parse_node_ref(target_payload: str, module_name: str) -> NodeRef:
    target_type, target_path = target_payload.split(":", 1)
    return NodeRef(target_path, LinkType[target_type], module_name)


# @visibility: private
def serialize_node_ref(node: NodeRef) -> str:
    return f"{node.file_type}:{node.strpath}"


# @visibility: private
def err_invalid_modules(invalid_modules: Collection[str]) -> None:
    if len(invalid_modules) == 1:
        raise ValueError(
            f"Detected a non-existent module in lockfile: {next(invalid_modules)}"
        )

    for module in invalid_modules:
        logger.error("Module %s does not exist", module)

    raise ValueError(
        f"Detected {len(invalid_modules)} non-existent modules in lockfile, please check the logs above"
    )


# @visibility: private
def warn_invalid_modules(invalid_modules: Collection[str]) -> None:
    for module in invalid_modules:
        logger.warning("Module %s does not exist, removed from lockfile buffer", module)


__all__ = ["LockFileProvider"]
