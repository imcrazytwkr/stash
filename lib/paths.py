from typing import Iterable, Iterator, Union
from pathlib import Path
from os import PathLike
import logging

# @visibility: private
logger = logging.getLogger(__name__)


# @visibility: private
NODE_SEPARATOR = "/"


def iterate_files(root: Path) -> Iterator[Path]:
    assert root.is_absolute()
    assert root.is_dir()

    for dirpath, _, files in root.walk():
        for filename in files:
            filepath = dirpath.joinpath(filename)
            if filepath.is_dir():
                # We should never end up here but better be safe than sorry
                continue

            yield filepath


def unlink_recursively(root: Path, strict: bool = False) -> None:
    if root.is_symlink() or root.is_file():
        unlink_file(root, strict)
        return

    for dirpath, dirs, files in root.walk(top_down=False):
        for name in files:
            unlink_file(dirpath.joinpath(name), strict)

        for name in dirs:
            unlink_dir(dirpath.joinpath(name), strict)

    unlink_dir(root, strict)


# @visibility: private
def unlink_file(filepath: Path, strict: bool = False) -> None:
    try:
        filepath.unlink(missing_ok=not strict)
    except OSError as err:
        if strict:
            raise err

        logger.error("%s: %s", err.strerror, filepath)


# @visibility: private
def unlink_dir(dirpath: Path, strict: bool = False) -> None:
    # NOTE: we also treat symlinks as files
    assert dirpath.is_dir()

    try:
        dirpath.rmdir()
    except OSError as err:
        if strict:
            raise err

        logger.error("%s: %s", err.strerror, dirpath)


PathParts = Union[str, Iterable[str], PathLike[str]]


def as_string(parts: PathParts) -> str:
    if isinstance(parts, str):
        return parts

    if isinstance(parts, Iterable):
        return NODE_SEPARATOR.join(parts)

    assert isinstance(parts, Path)
    assert not parts.is_absolute()
    return as_string(parts.parts)


def as_parts(parts: PathParts) -> list[str]:
    if isinstance(parts, str):
        return parts.split(NODE_SEPARATOR)

    if isinstance(parts, Iterable):
        return list(parts)

    assert isinstance(parts, Path)
    assert not parts.is_absolute()
    return as_parts(parts.parts)


def is_symlink_target_outside(path: Path, root: Path) -> bool:
    if not path.is_symlink():
        return False

    try:
        target = path.resolve(strict=True)
    except:
        logger.warning("Symlink %s could not be resolved", path)
        # Skipping this thing
        return True

    return not target.is_relative_to(root)


__all__ = [
    "iterate_files",
    "unlink_recursively",
    "PathParts",
    "as_string",
    "as_parts",
    "is_symlink_target_outside",
]
