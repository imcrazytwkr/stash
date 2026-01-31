from typing import Generic, Iterator, Optional, Self, TypeVar
from pathlib import Path

from .paths import PathParts, as_string

T = TypeVar("T")


class PathMap(Generic[T]):

    pathdict: dict[str, T] = {}

    def __init__(self) -> None:
        self.pathdict = {}

    def is_empty(self) -> bool:
        return len(self.pathdict) == 0

    def add(self, key: PathParts, value: T) -> Self:
        keystr = as_string(key)

        if keystr in self.pathdict:
            raise KeyError(f"Key {keystr} is already set")

        return self.put(keystr, value)

    def put(self, key: PathParts, value: T) -> Self:
        self.pathdict[as_string(key)] = value
        return self

    def get(self, key: PathParts, default: Optional[T] = None) -> Optional[T]:
        return self.pathdict.get(as_string(key), default)

    def values(self) -> Iterator[T]:
        return self.pathdict.values()


__all__ = ["PathMap"]
