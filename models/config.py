from typing import Optional, Union
from pathlib import Path
import logging

from .action import Action
from .existing_file_policy import ExistingFilePolicy


class Config:
    """Class for efficintly storing typed configuration for Stash"""

    # Self-explanatory
    action: Action

    # Self-explanatory
    # NOTE: changes nothing for prepare action
    dry_run: bool

    # Self-explanatory
    # NOTE: may be useful outside logging
    verbosity: int

    # Stash directory
    # NOTE: replaces `--dir` from Stow
    # @default: CWD
    source_dir: Path

    # Target directory, usually homedir
    # @default: HOME
    target_dir: Path

    # Lockfile path
    # @default : Linkfile.lock inside stash dir
    lockfile: Path

    # What to do if target file already exists
    # NOTE: replaces `--adopt` from Stow
    existing_file_policy: ExistingFilePolicy

    modules: list[Path]

    def __init__(
        self: Config,
        action: Union[Action, str, None] = None,
        dry_run: Optional[bool] = None,
        verbosity: Optional[int] = None,
        source_dir: Union[str, Path, None] = None,
        target_dir: Union[str, Path, None] = None,
        lockfile: Union[str, Path, None] = None,
        existing_file_policy: Union[ExistingFilePolicy, str, None] = None,
        modules: Optional[list[str]] = None,
    ):

        self.action = normalize_action(action)

        if self.action == Action.PREPARE:
            self.dry_run = True
        else:
            self.dry_run = bool(dry_run)

            # Because APPLY with dry-run flag is just PREPARE
            if self.action == Action.APPLY and self.dry_run:
                self.action = Action.PREPARE

        self.verbosity = normalize_verbosity(verbosity)

        self.source_dir = normalize_to_path(source_dir, Path.cwd())
        if not self.source_dir.is_dir():
            raise TypeError(
                f"Source path {source_dir} is not a directory or does not exist"
            )

        self.target_dir = normalize_to_path(target_dir, Path.home())
        if not self.target_dir.is_dir():
            raise TypeError(
                f"Target path {target_dir} is not a directory or does not exist"
            )

        self.lockfile = normalize_to_path(
            lockfile, self.source_dir.joinpath("Linkfile.lock")
        )

        if self.lockfile.exists() and not self.lockfile.is_file():
            raise TypeError(f"Lockfile {self.lockfile} exists but is not a file")

        self.existing_file_policy = normalize_existing_file_policy(existing_file_policy)

        assert len(modules) > 0

        self.modules = []
        module_names: set[str] = set()

        for module_name in modules:
            if module_name in module_names:
                continue

            module_names.add(module_name)

            module_path = self.source_dir.joinpath(module_name)
            if not module_path.is_dir():
                raise ValueError(
                    f"Package {module_name} is not a directory or does not exist"
                )

            self.modules.append(module_path)

    # Returns Python logging level depending on verbosity argument
    # TODO: consider reimplementing as a parameter
    def get_logging_level(self: Config) -> int:
        if self.verbosity == 0:
            return logging.WARNING

        # @see: https://docs.python.org/3/howto/logging.html#logging-levels
        return (MAX_VERBOSITY - self.verbosity + 1) * 10

    def contains_module(self: Config, module_name: str) -> bool:
        for module in self.modules:
            if module.name == module_name:
                return True

        return False


# @visibility: private
def normalize_action(raw: Union[ExistingFilePolicy, str, None]) -> Action:
    if raw is None:
        return Action.APPLY

    if isinstance(raw, Action):
        return raw

    assert isinstance(raw, str)
    if len(raw) == 0:
        return Action.APPLY

    # No need to try-catch here because actions are defined in argparser
    # as `store_const` meaning if action is invalid here, it's a developer
    # error
    return Action(raw.upper())


# @visibility: private
MAX_VERBOSITY = 2


# @visibility: private
def normalize_verbosity(raw: Optional[int]) -> int:
    if raw is None:
        return 0

    assert isinstance(raw, int)

    # No need for fancy error here because receiving negative values in this
    # parameter means it's either a developer error or an argparse bug
    assert raw >= 0

    if raw > MAX_VERBOSITY:
        return MAX_VERBOSITY

    return raw


# @visibility: private
def normalize_to_path(raw: Union[str, Path, None], default: Path) -> Path:
    if raw is None:
        return default

    if isinstance(raw, Path):
        return Path.resolve()

    assert isinstance(raw, str)
    if len(raw) == 0:
        return default

    return normalize_to_path(Path(raw), default)


# @visibility: private
def normalize_existing_file_policy(
    raw: Union[ExistingFilePolicy, str, None],
) -> ExistingFilePolicy:
    if raw is None:
        return ExistingFilePolicy.ERROR

    if isinstance(raw, ExistingFilePolicy):
        return raw

    assert isinstance(raw, str)
    if len(raw) == 0:
        return ExistingFilePolicy.ERROR

    try:
        return ExistingFilePolicy[raw.upper()]
    except KeyError:
        raise ValueError(
            f"Type {raw} is not a valid existing file handling policy type"
        )


__all__ = ["Config"]
