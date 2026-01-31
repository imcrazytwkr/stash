from pathlib import Path

from models import Config, LockFile


class ApplyAction:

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
        self.source_dir = config.source_dir
        self.target_dir = config.target_dir

        self.source_state = source_state
        self.target_state = target_state

    def apply_target_state(self, strict: bool = False) -> int:
        return self.remove_nodes(strict) + self.link_nodes()

    def remove_nodes(self, strict: bool = False) -> int:
        remove_count = 0
        for node in self.source_state.values():
            linked = self.source_state.get(node.parts)

            # no need to check for None because None != any tuple
            if linked == node:
                continue

            self.target_dir.joinpath(*node.parts).unlink(missing_ok=not strict)
            remove_count += 1

        return remove_count

    def link_nodes(self) -> int:
        link_count = 0
        for node in self.target_state.values():
            existing = self.source_state.get(node.parts)

            # no need to check for None because None != any tuple
            if existing == node:
                continue

            link_source = self.target_dir.joinpath(*node.parts)
            assert not link_source.exists()

            link_target = self.source_dir.joinpath(node.module_name, *node.parts)
            assert link_target.exists()

            link_source.link_to(link_target.relative_to(link_source))
            link_count += 1

        return link_count
