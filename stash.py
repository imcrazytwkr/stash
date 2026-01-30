#!/usr/bin/env python3

import logging
import sys

from providers import LockFileProvider
from models import Action, LinkType
from lib.args import parse_options
from actions import PrepareAction

if __name__ == "__main__":
    config = parse_options(sys.argv[1:])
    logging.basicConfig(
        format="[%(levelname)s] (%(name)s): %(message)s",
        level=config.get_logging_level(),
    )

    logging.debug("Action: %s", config.action)
    logging.debug("Dry-run: %s", config.dry_run)

    lockfile_provider = LockFileProvider(config)
    lockfile = lockfile_provider.get(strict=True)

    if config.action == Action.REVERSE:
        raise NotImplementedError("Reverse action is not yet implemented")

    logging.debug("Source: %s", config.source_dir)
    logging.debug(config.target_dir)
    logging.debug(config.existing_file_policy)
    logging.debug("Modules:")
    for module_name in config.modules:
        logging.debug(f"- {module_name}")

    prepare_action = PrepareAction(config, lockfile)
    for node in prepare_action.get_mapping():
        assert node.file_type == LinkType.SYMLINK
        logging.info("<%s> %s", node.module_name, node.strpath)
