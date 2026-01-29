from typing import NamedTuple, Self


NODE_SEPARATOR = "/"


class RadixMatch(NamedTuple):
    matching_parts: list[str]
    remaining_prefix: list[str]
    remaining_parts: list[str]


class PrefixError(KeyError):

    node: RadixNode

    def __init__(self: Self, message: str, node: RadixNode) -> None:
        super().__init__(message)
        self.node = node


class RadixNode:

    prefix: list[str]

    # This is a dict of _edges_. It stores nodes indexed by their prefixes' first part.
    # Since a single parent difference is enough to break the tree, this is good enough.
    edges: dict[str, Self]

    def __init__(self: RadixNode, prefix: list[str] = []) -> None:
        self.edges = {}
        self.prefix = prefix

    def is_empty(self: Self) -> bool:
        return len(self.edges) == 0

    def merge_with(self: RadixNode, other: RadixNode) -> None:
        first_part = other.prefix[0]
        assert first_part in self.edges
        assert self.edges[first_part] == other

        self.prefix += child_node.prefix
        self.edges = child_node.edges

    def match(self: RadixNode, parts: list[str]) -> RadixMatch:
        i = min(len(self.prefix), len(parts))
        while self.prefix[i] != parts[i]:
            i -= 1

        i += 1  # Because we're readling with non-inclusive tail indexes
        return RadixMatch(self.prefix[:i], self.prefix[i:], parts[i:])

    def insert(self: RadixNode, parts: list[str], *args) -> Self:
        if len(parts) == 0:
            raise ValueError("Cannot insert root node into other node")

        # If prefix equals to word, we have arrived at the node and there's no reason to do anything
        if self.prefix == parts:
            raise PrefixError(NODE_SEPARATOR.join(parts), self)

        first_part = parts[0]
        # Case 2: The node has no edges that have a prefix to the word
        # Solution: We create an edge from the current node to a new one
        # containing the word
        if first_part not in self.edges:
            new_node = self.__class__(parts, *args)
            self.edges[first_part] = new_node
            return new_node

        existing_node = self.edges[first_part]
        m = existing_node.match(parts)
        # matching_parts, remaining_prefix, remaining_parts = existing_node.match(parts)

        # Case 3: The node prefix is equal to the matching
        # Solution: We insert remaining word on the next node
        if len(m.remaining_prefix) == 0:
            try:
                return existing_node.insert(m.remaining_parts, *args)
            except PrefixError as err:
                # Parts parameter already includes all the child parts
                # so we don't have to care about extracting them
                raise PrefixError(NODE_SEPARATOR.join(parts), err.node)

        # Case 4: The word is greater equal to the matching
        # Solution: Create a node in between both nodes, change
        # prefixes and add the new node for the remaining word
        new_node = self.__class__(m.matching_parts, *args)

        # Attaching existing node and mutating its prefix
        existing_node.prefix = m.remaining_prefix
        new_node.edges[m.remaining_prefix[0]] = existing_node

        # Optionally attaching new node, if we have anything to attach
        if len(m.remaining_parts) > 0:
            new_node.insert(m.remaining_parts)

        self.edges[first_part] = new_node
        return new_node

    def find(self: RadixNode, parts: list[str]) -> Self:
        first_part = parts[0]
        if not first_part in self.edges:
            return None

        existing_node = self.edges[first_part]
        assert isinstance(existing_node, RadixNode)

        m = existing_node.match(parts)

        # If there is remaining prefix, the word can't be on the tree
        if len(m.remaining_prefix) > 0:
            return None

        # We have word remaining so we check the next node
        if len(m.remaining_parts) > 0:
            return existing_node.find(m.remaining_parts)

        # Existing node is the one we need
        assert len(m.matching_parts) == len(existing_node.prefix)
        return existing_node

    def delete(self: RadixNode, parts: list[str]) -> bool:
        first_part = parts[0]
        if not first_part in self.edges:
            return False

        existing_node = self.edges[first_part]
        assert isinstance(existing_node, RadixNode)

        m = existing_node.match(parts)

        # If there is remaining prefix, the word is not on the tree
        if len(m.remaining_prefix) > 0:
            return False

        # This applies when the word and the prefix are equal
        if len(m.remaining_parts) > 0:
            return existing_node.delete(m.remaining_parts)

        edge_count = len(existing_node.edges)

        # If there is more than 1 edge, we don't need to do anything
        if edge_count > 1:
            return False

        # If there is 1 edge, we merge it with its child
        if edge_count == 1:
            existing_node.merge_with(next(iter(existing_node.edges.values())))
            return True

        del self.edges[first_part]

        # If we only have single child left, merge the node
        if len(self.edges) == 1:
            self.merge_with(next(iter(self.edges.values())))

        return True


__all__ = ["RadixMatch", "RadixNode"]
