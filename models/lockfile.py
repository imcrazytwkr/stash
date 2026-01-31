from typing import Iterator, Optional, Self
from collections import defaultdict

from lib.paths import PathParts, as_string
from lib.path_map import PathMap
from .link_type import LinkType
from .node_ref import NodeRef


class LockFile(PathMap[NodeRef]):

    moduledict: dict[str, set[str]]

    def __init__(self) -> None:
        super().__init__()
        self.moduledict = defaultdict(set)

    def put(self, key: PathParts, value: NodeRef) -> Self:
        if value.file_type != LinkType.SYMLINK:
            raise ValueError(f"Only SYMLINK nodes are allowed in LockFile")

        assert value.module_name is not None
        assert len(value.module_name) > 0

        keystr = as_string(key)
        if keystr in self.pathdict:
            self.moduledict[self.pathdict.pop(keystr).module_name].remove(keystr)

        self.pathdict[keystr] = value
        self.moduledict[value.module_name].add(keystr)
        return self

    def module_names(self) -> Iterator[str]:
        for key in tuple(self.moduledict.keys()):
            if len(self.moduledict[key]) == 0:
                del self.moduledict[key]
                continue

            yield key

    def module_files(self, module_name: str) -> Iterator[NodeRef]:
        for keystr in self.moduledict[module_name]:
            yield self.pathdict[keystr]


__all__ = ["LockFile"]
