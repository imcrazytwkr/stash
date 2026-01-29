from typing import NamedTuple, Type
from pathlib import Path

from .link_type import LinkType


class Link(NamedTuple):
    link_path: Path
    target_path: Path
    target_type: LinkType

    @classmethod
    def from_pair(klass: Type[Link], link_path_str: str, target_payload: str) -> Link:
        target_type_str, target_path_str = target_payload.split(":", 1)
        return klass(
            link_path=Path(link_path_str),
            target_path=Path(target_path_str),
            target_type=LinkType[target_type_str],
        )

    def to_pair(self: Link) -> tuple[str, str]:
        return (str(self.link_path), f"{self.target_type}:{self.target_path}")
