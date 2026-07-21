from pathlib import Path
import logging

from models import Config, ExistingFilePolicy, LockFile
from lib.paths import unlink_recursively

# @visibility: private
logger = logging.getLogger(__name__)


class ApplyAction:

    existing_file_policy: ExistingFilePolicy

    source_dir: Path

    target_dir: Path

    source_state: LockFile

    target_state: LockFile

    def __init__(
        self,
        config: Config,
        source_state: LockFile,
        target_state: LockFile,
    ) -> None:
        self.existing_file_policy = config.existing_file_policy
        self.source_dir = config.source_dir
        self.target_dir = config.target_dir

        self.source_state = source_state
        self.target_state = target_state

    def apply_target_state(self, strict: bool = False) -> int:
        return self.remove_nodes(strict) + self.link_nodes(strict)

    def remove_nodes(self, strict: bool = False) -> int:
        remove_count = 0
        for node in self.source_state.values():
            linked = self.target_state.get(node.parts)

            # no need to check for None because None != any tuple
            if linked == node:
                continue

            target_path = self.target_dir.joinpath(*node.parts)
            target_path.unlink(missing_ok=not strict)

            # working off of min-depth here is safe because we need to
            # clean up everything inside target dir if possible
            self._cleanup_empty_parents(target_path, len(node.parts) - 1)
            remove_count += 1

        return remove_count

    def _cleanup_empty_parents(self, node: Path, depth: int) -> None:
        # Bottom-up cleanup: rmdir now-empty directories left behind after
        # unlinking a leaf. rmdir succeeds only on empty dirs (one syscall),
        # so non-empty or non-dir ancestors abort the walk immediately.
        parent = node.parent
        while depth > 0:
            try:
                parent.rmdir()
                parent = parent.parent
                depth -= 1
            except OSError:
                break

    def link_nodes(self, strict: bool = False) -> int:
        link_count = 0
        for node in self.target_state.values():
            existing = self.source_state.get(node.parts)

            # no need to check for None because None != any tuple
            if existing == node:
                continue

            link_target = self.source_dir.joinpath(node.module_name, *node.parts)
            assert link_target.exists()

            link_source = self.target_dir.joinpath(*node.parts)

            # Already pointing where we want -- nothing to do.
            if link_source.is_symlink() and link_source.resolve() == link_target:
                logger.info(
                    "Target %s already points to %s, skipping",
                    link_source,
                    link_target,
                )
                continue

            # A real, empty directory where a symlink is wanted: this is a
            # directory that should fold into a single symlink (its managed
            # leaves have just been removed by ``remove_nodes``). Only an
            # *empty* directory is collapsed, so unmanaged content is never
            # touched here -- it falls through to the conflict policy below.
            if (
                link_source.is_dir()
                and not link_source.is_symlink()
                and not any(link_source.iterdir())
            ):
                link_source.rmdir()
            elif link_source.exists() or link_source.is_symlink():
                if strict or self.existing_file_policy == ExistingFilePolicy.ERROR:
                    raise ValueError(f"Target {link_target} already exists")

                if self.existing_file_policy == ExistingFilePolicy.KEEP:
                    logger.info("Target %s already exists, keeping as-is", link_source)
                    continue

                assert self.existing_file_policy == ExistingFilePolicy.OVERWRITE
                logger.warning("Overwriting target %s", link_source)
                unlink_recursively(link_source)

            link_source.parent.mkdir(parents=True, exist_ok=True)
            link_source.symlink_to(
                link_target.relative_to(link_source.parent, walk_up=True)
            )
            link_count += 1

        return link_count
