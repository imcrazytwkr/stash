#!/usr/bin/env python3

from typing import Sequence
import logging
import sys

from actions import PrepareAction, ReverseAction, ApplyAction
from providers import LockFileProvider
from lib.args import parse_options
from models import Action


def main(args: Sequence[str]) -> None:
    config = parse_options(args)
    logging.basicConfig(
        format="[%(levelname)s] (%(name)s): %(message)s",
        level=config.get_logging_level(),
    )

    logger = logging.getLogger(__name__)

    logger.debug("Action: %s", config.action)
    logger.debug("Dry-run: %s", config.dry_run)

    logger.debug("Source: %s", config.source_dir)
    logger.debug(config.target_dir)
    logger.debug(config.existing_file_policy)
    logger.debug("Modules:")
    for module_name in config.modules:
        logging.debug(f"- {module_name}")

    lockfile_provider = LockFileProvider(config)
    lockfile = lockfile_provider.get(strict=True)

    match config.action:
        case Action.PREPARE:
            prepare_action = PrepareAction(config, lockfile)
            prepare_action.log_target_state()
        case Action.APPLY:
            prepare_action = PrepareAction(config, lockfile)
            target_state = prepare_action.get_target_state()

            apply_action = ApplyAction(config, lockfile, target_state)
            action_count = apply_action.apply_target_state()

            if action_count == 0:
                logger.info("Link state did not change, nothing has been done")
                return

            lockfile_provider.put(target_state)
        case Action.REVERSE:
            prepare_action = ReverseAction(config, lockfile)

            if config.dry_run:
                prepare_action.log_deletions()
                return

            target_state = prepare_action.get_target_state()
            apply_action = ApplyAction(config, lockfile, target_state)

            # Calling `ApplyAction#apply_target_state` will only
            # waste memory and CPU on useless operations
            action_count = apply_action.remove_nodes()

            if action_count == 0:
                logger.info("Link state did not change, nothing has been done")
                return

            lockfile_provider.put(target_state)


__all__ = ["main"]

if __name__ == "__main__":
    main(sys.argv[1:])
