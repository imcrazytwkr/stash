from typing import Iterator, Optional, Type
import logging

from models import LinkType, NodeRef
from errors import PrefixError
from .paths import as_string

# @visibility: private
logger = logging.getLogger(__name__)


class FileNode:

    prefix: list[str]

    file_type: LinkType

    module_name: Optional[str]

    edges: dict[str, FileNode]

    def __init__(
        self,
        prefix: list[str],
        file_type: LinkType,
        module_name: Optional[str] = None,
    ) -> None:
        self.prefix = prefix
        self.file_type = file_type

        if file_type == LinkType.SYMLINK:
            if module_name is None or len(module_name) == 0:
                raise ValueError("module name must be supplied for symlink nodes")
        else:
            if module_name is not None:
                raise ValueError(f"module name is not supported for {file_type} nodes")

        self.module_name = module_name
        self.edges = {}

    @classmethod
    def create_root(klass) -> FileNode:
        return klass([], LinkType.DIR)

    def node_ref(self) -> NodeRef:
        return NodeRef(self.prefix, self.file_type, self.module_name)

    # Check if this node is a leaf (has no edges)
    def is_leaf(self) -> bool:
        return len(self.edges) == 0

    # The root node represents the target directory itself.
    def is_root(self) -> bool:
        return len(self.prefix) == 0

    def get_str_prefix(self) -> str:
        return as_string(self.prefix)

    def insert(
        self,
        prefix: list[str],
        file_type: LinkType,
        module_name: Optional[str] = None,
    ) -> FileNode:
        if len(prefix) == 0:
            if self.file_type == LinkType.DIR:
                return self

            raise PrefixError("Node already exists", self.node_ref())

        first_part = prefix[0]
        if not first_part in self.edges:
            if self.file_type != LinkType.DIR:
                raise ValueError(
                    f"Cannot add children to {self.file_type} node with prefix {self.get_str_prefix()}"
                )

            new_node = FileNode(prefix, file_type, module_name)
            self.edges[first_part] = new_node
            return new_node

        existing_node = self.edges[first_part]

        common_prefix_length = get_common_prefix_length(existing_node.prefix, prefix)
        assert common_prefix_length > 0

        if common_prefix_length == len(existing_node.prefix):
            assert len(prefix) >= common_prefix_length

            # Only unfold when the new path is strictly deeper than the
            # existing folded symlink (same path = idempotent, not unfold).
            if (
                len(prefix) > common_prefix_length
                and existing_node.file_type == LinkType.SYMLINK
            ):
                existing_node.file_type = LinkType.DIR
                existing_node.module_name = None

            return existing_node.insert(
                prefix[common_prefix_length:], file_type, module_name
            )

        if common_prefix_length == len(prefix):
            assert common_prefix_length < len(existing_node.prefix)

            if file_type != LinkType.DIR:
                raise PrefixError(
                    f"Cannot insert {file_type} node before {existing_node.file_type} node",
                    existing_node.node_ref(),
                )

            new_node = FileNode(prefix, LinkType.DIR)
            self.set_edge(new_node)

            existing_node.prefix = existing_node.prefix[common_prefix_length:]
            new_node.set_edge(existing_node)

            return new_node

        # Nodes diverge
        existing_node.prefix = existing_node.prefix[common_prefix_length:]

        new_node = FileNode(prefix[:common_prefix_length], LinkType.DIR)
        new_node.set_edge(existing_node)
        self.set_edge(new_node)

        return new_node.insert(prefix[common_prefix_length:], file_type, module_name)

    def set_edge(self, edge: FileNode) -> None:
        self.edges[edge.prefix[0]] = edge

    def find(self, prefix: list[str]) -> Optional[FileNode]:
        if len(prefix) == 0:
            return None

        first_part = prefix[0]
        if not first_part in self.edges:
            return None

        existing_node = self.edges[first_part]
        common_prefix_length = get_common_prefix_length(prefix, existing_node.prefix)

        if common_prefix_length == len(prefix):
            return existing_node

        return existing_node.find(prefix[common_prefix_length:])

    def can_squash(self) -> bool:
        if self.is_leaf():
            return False

        assert self.file_type == LinkType.DIR

        # NOTE: I can optimise this code further but performance benefit from
        # doing so seems quite dubious compared to impact on code readability
        edge_types = frozenset(e.squash().file_type for e in self.edges.values())
        if len(edge_types) > 1 or not LinkType.SYMLINK in edge_types:
            return False

        # The root node represents the target directory itself and must
        # never be collapsed into a symlink.
        if self.is_root():
            return False

        # At this point all edges are symlinks so we have to check they all
        # of them point to the same module
        module_names = frozenset(e.module_name for e in self.edges.values())
        return len(module_names) == 1

    def squash(self) -> FileNode:
        if self.can_squash():
            new_module_name = next(iter(self.edges.values())).module_name
            assert isinstance(new_module_name, str)
            assert len(new_module_name) > 0

            self.file_type = LinkType.SYMLINK
            self.module_name = new_module_name
            self.edges.clear()

        return self

    def iterleaves(self, current_prefix: list[str] = []) -> Iterator[NodeRef]:
        if len(current_prefix) == 0:
            full_prefix = self.prefix
        else:
            full_prefix = current_prefix + self.prefix

        if self.is_leaf():
            yield NodeRef(full_prefix, self.file_type, self.module_name)
            return

        for edge in self.edges.values():
            for leaf in edge.iterleaves(full_prefix):
                yield leaf

    def leaves(self) -> list[NodeRef]:
        return list(self.iterleaves())


# NOTE: more pythonic way of implementing this would be to iterate
# over zip product of lists but its memory complexity is rudiculous
# if all we need is count
#
# @visibility: private
def get_common_prefix_length(a: list[str], b: list[str]) -> int:
    length = 0
    for i in range(min(len(a), len(b))):
        if a[i] != b[i]:
            break

        length += 1

    return length


__all__ = ["FileNode", "PrefixError"]
