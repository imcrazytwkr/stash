from models import NodeRef


class PrefixError(KeyError):

    node: NodeRef

    def __init__(self: Self, message: str, node: NodeRef) -> None:
        super().__init__(message)
        self.node = node


__all__ = ["PrefixError"]
