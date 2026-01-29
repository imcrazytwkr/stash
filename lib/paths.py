from typing import Iterator
from pathlib import Path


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
