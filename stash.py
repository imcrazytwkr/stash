#!/usr/bin/env python3

import logging
import sys

from models import Action, FileMapping
from lib.args import parse_options
from actions import ApplyAction

if __name__ == "__main__":
    config = parse_options(sys.argv[1:])
    logging.basicConfig(
        format="[%(levelname)s] (%(name)s): %(message)s",
        level=config.get_logging_level(),
    )

    logging.debug("Action: %s", config.action)
    logging.debug("Dry-run: %s", config.dry_run)

    if config.action == Action.REVERSE:
        raise NotImplementedError("Reverse action is not yet implemented")

    logging.debug("Source: %s", config.source_dir)
    logging.debug(config.target_dir)
    logging.debug(config.existing_file_policy)
    logging.debug("Modules:")
    for module_name in config.modules:
        logging.debug(f"- {module_name}")

    apply_action = ApplyAction(config)
    for path, module_name in apply_action.plan():
        logging.info(f"<{module_name}> {path}")
