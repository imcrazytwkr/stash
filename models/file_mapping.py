from pathlib import Path


class FileMapping:

    # Source-dir/Stash-dir from Config
    # I feel no need to pass a reference to the whole config just for it
    source_dir: Path

    # Path where symlink is going to reside
    link_path: Path

    # Path where symlink is going to point to
    link_target: Path

    def __init__(
        self: FileMapping,
        source_dir: Path,
        target_dir: Path,
        file_path: Path,
    ) -> None:
        self.source_dir = source_dir
        assert self.source_dir.is_dir()

        self.link_path = target_dir.joinpath(file_path)

        self.link_target = source_dir.joinpath(file_path)
        assert self.link_target.is_file()

    def has_conflict(self: FileMapping) -> bool:
        if not self.target_file.exists():
            return False

        if not self.target_file.is_symlink():
            return True

        # NOTE: I do not want to rely on readlink because it returns string which may
        # be relative and then a whole lot of logic within target_file
        resolved_target = self.target_file.resolve()

        return not resolved_target.relative_to(self.source_dir)

    def get_link_target_path(self: FileMapping) -> Path:
        # I'm using relative symlinks to mimic the behaviour of Stow
        return self.link_target.relative_to(self.link_path.parent, walk_up=True)
