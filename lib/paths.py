from typing import Iterable, Iterator
from pathlib import Path
from os import PathLike


# @visibility: private
NODE_SEPARATOR = "/"

# def collect_files(root: Path) -> list[Path]:
#     assert root.is_absolute()
#     assert root.is_dir()
#
#     return [
#         parent.joinpath(file).relative_to(root)
#         for parent, _, files in module_root.walk()
#         for file in files
#     ]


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
    if isinstance(parts, Iterable):
        return list(parts)

    if isinstance(parts, str):
        return parts.split(NODE_SEPARATOR)

    assert isinstance(parts, Path)
    assert not parts.is_absolute()
    return as_parts(parts.parts)
