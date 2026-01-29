from typing import NamedTuple, Optional

from .link_type import LinkType


class NodeRef(NamedTuple):
    prefix: list[str]
    file_type: LinkType
    module_name: Optional[str]
