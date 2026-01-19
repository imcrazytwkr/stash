#!/usr/bin/env python3

import logging
import sys

from lib.args import parse_options

if __name__ == "__main__":
    config = parse_options(sys.argv[1:])
    print(config.action)
    print(config.dry_run)
    print(config.verbosity)

    level = config.get_logging_level()
    print(level)
    print(logging.getLevelName(level))

    print(config.source_dir)
    print(config.target_dir)
    print(config.existing_file_policy)
    print("Modules:")
    for module_name in config.modules:
        print(f"- {module_name}")
