from typing import NamedTuple, Optional
from pathlib import Path

from lib.paths import PathParts, as_string, as_parts
from .link_type import LinkType


class NodeRef(NamedTuple):

    # TODO: consider refactoring into `tuple[str, ...]`
    parts: list[str]

    file_type: LinkType

    # NOTE: normally should be None for non-symlink nodes, however
    # inherent lack of checking is abused within LockFileProvider
    # to check lockfile contents against actual file tree
    module_name: Optional[str] = None

    @classmethod
    def for_file(klass, parts: PathParts) -> NodeRef:
        return klass(as_parts(parts), LinkType.FILE)

    @classmethod
    def for_dir(klass, parts: PathParts) -> NodeRef:
        return klass(as_parts(parts), LinkType.DIR)

    @classmethod
    def for_link(klass, parts: PathParts, module_name: str) -> NodeRef:
        return klass(as_parts(parts), LinkType.SYMLINK, module_name)

    @property
    def path(self) -> Path:
        return Path(*self.parts)

    @property
    def strpath(self) -> str:
        return as_string(self.parts)

    def with_file_type(self, file_type: LinkType) -> NodeRef:
        return NodeRef(self.parts, file_type, self.module_name)
