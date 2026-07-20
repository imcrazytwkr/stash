from typing import Collection
from itertools import chain
from pathlib import Path
import json
import logging

from models import Config, LinkType, LockFile, NodeRef
from lib.paths import as_parts, is_symlink_target_outside

# @visibility: private
logger = logging.getLogger(__name__)


class LockFileProvider:

    lockfile_path: Path

    source_dir: Path

    target_dir: Path

    def __init__(self, config: Config) -> None:
        self.lockfile_path = config.lockfile
        self.source_dir = config.source_dir
        self.target_dir = config.target_dir

    def get(self, strict=False) -> LockFile:
        if not self.lockfile_path.exists():
            return LockFile()

        payload = self.read()

        invalid_modules = tuple(
            module_name
            for module_name in payload.keys()
            if not self.is_valid_module(module_name)
        )

        if len(invalid_modules) > 0:
            if strict:
                err_invalid_modules(invalid_modules)

            warn_invalid_modules(invalid_modules)
            for module in invalid_modules:
                del payload[module]

        if len(payload) == 0:
            raise ValueError(f"No valid modules found in lockfile {self.lockfile_path}")

        error_count = sum(
            not self.is_valid_node(node)
            for node in chain.from_iterable(payload.values())
        )

        if error_count > 0:
            raise ValueError(
                f"Detected {error_count} errors while parsing lockfile {self.lockfile_path}"
            )

        result = LockFile()

        for node in chain.from_iterable(payload.values()):
            result.add(
                node.parts,
                node.with_file_type(LinkType.SYMLINK),
            )

        return result

    def put(self, payload: LockFile) -> None:
        if payload.is_empty():
            self.unlink()
            return

        contents = {
            module: list(payload.module_files(module))
            for module in payload.module_names()
        }

        self.write(contents)

    def is_valid_module(self, module_name: str) -> bool:
        return self.source_dir.joinpath(module_name).is_dir()

    def is_valid_node(self, node: NodeRef) -> bool:
        module = self.source_dir.joinpath(node.module_name)
        source = module.joinpath(*node.parts)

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
                if not source.exists():
                    logger.error(
                        "Invalid lockfile contents: source %s does not exist",
                        node.strpath,
                    )

                    return False

                if is_symlink_target_outside(source, module):
                    logger.error(
                        "Invalid lockfile contents: source symlink %s points outside module %s",
                        node.strpath,
                        node.module_name,
                    )

                    return False

        target = self.target_dir.joinpath(*node.parts)

        if not target.is_symlink():
            logger.error(
                "Invalid lockfile contents: target symlink %s is not a symlink",
                node.strpath,
            )

            return False

        if is_symlink_target_outside(target, module):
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

        module = self.source_dir.joinpath(node.module_name)
        source = module.joinpath(*node.parts)
        if source.is_symlink():
            if is_symlink_target_outside(source, module):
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
        if not self.lockfile_path.exists():
            return {}

        assert self.lockfile_path.is_file()
        with open(self.lockfile_path) as infile:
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
        assert not self.lockfile_path.exists() or self.lockfile_path.is_file()

        obj = {
            module_name: sorted([serialize_node_ref(node) for node in nodes])
            for module_name, nodes in payload.items()
        }

        with open(self.lockfile_path, "w") as outfile:
            json.dump(obj, outfile, ensure_ascii=False, sort_keys=True, indent=2)

    def unlink(self) -> None:
        if not self.lockfile_path.exists():
            return

        assert self.lockfile_path.is_file()
        self.lockfile_path.unlink()


# @visibility: private
def parse_node_ref(target_payload: str, module_name: str) -> NodeRef:
    target_type, target_path = target_payload.split(":", 1)
    return NodeRef(as_parts(target_path), LinkType[target_type], module_name)


# @visibility: private
def serialize_node_ref(node: NodeRef) -> str:
    return f"{node.file_type}:{node.strpath}"


# @visibility: private
def err_invalid_modules(invalid_modules: Collection[str]) -> None:
    err_count = len(invalid_modules)
    if err_count == 1:
        raise ValueError(
            f"Detected a non-existent module in lockfile: {next(iter(invalid_modules))}"
        )

    for module in invalid_modules:
        logger.error("Module %s does not exist", module)

    raise ValueError(
        f"Detected {err_count} non-existent modules in lockfile, please check the logs above"
    )


# @visibility: private
def warn_invalid_modules(invalid_modules: Collection[str]) -> None:
    for module in invalid_modules:
        logger.warning("Module %s does not exist, removed from lockfile buffer", module)


__all__ = ["LockFileProvider"]
