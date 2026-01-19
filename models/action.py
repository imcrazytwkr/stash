from enum import StrEnum


class Action(StrEnum):
    PREPARE = "PREPARE"
    APPLY = "APPLY"
    REVERSE = "REVERSE"


__all__ = ["Action"]
