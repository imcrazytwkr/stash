from enum import StrEnum


class LinkType(StrEnum):
    FILE = "FILE"
    DIR = "DIR"
    # I did not expect that you can chain symlinks but here we are
    SYMLINK = "SYMLINK"


__all__ = ["LinkType"]
