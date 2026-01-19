from enum import StrEnum


class ExistingFilePolicy(StrEnum):
    OVERWRITE = "OVERWRITE"
    KEEP = "KEEP"
    ERROR = "ERROR"


__all__ = ["ExistingFilePolicy"]
