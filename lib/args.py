from argparse import ArgumentParser
from typing import Sequence

from models import Action, Config, ExistingFilePolicy

parser = ArgumentParser(allow_abbrev=False)

parser.add_argument(
    "-n",
    "--dry-run",
    dest="dry_run",
    action="store_true",
    help="perform a trial run with no changes made",
)

parser.add_argument(
    "-v",
    "--verbose",
    dest="verbose",
    action="count",
    default=0,
    help="increase verbosity",
)

parser.add_argument(
    "-s",
    "--source",
    "--source-dir",
    dest="source_dir",
    type=str,
    metavar="DIR",
    help="set the source directory to [DIR] instead of current working directory",
)

parser.add_argument(
    "-t",
    "--target",
    "--target-dir",
    dest="target_dir",
    type=str,
    metavar="DIR",
    help="set the target directory to [DIR] instead of current user's HOME directory",
)

parser.add_argument(
    "modules",
    nargs="+",
    metavar="MODULE",
    help="modules to link into target directory or unlink from it",
)

parser.add_argument(
    "--existing",
    "--existing-file-policy",
    dest="existing_file_policy",
    type=ExistingFilePolicy,
    metavar="POLICY",
    choices=tuple(ExistingFilePolicy),
    help="set conflict resolution POLICY for files and directories that already exist in the target directory",
)

parser.add_argument(
    "-l",
    "--lockfile",
    dest="lockfile",
    type=str,
    metavar="FILE",
    help='set the location of lockfile to [FILE] instead of "Linkfile.lock" in the source directory',
)

action_group = parser.add_mutually_exclusive_group()

action_group.add_argument(
    "-P",
    "--prepare",
    dest="action",
    action="store_const",
    const=Action.PREPARE,
    help='only run the PREPARE stage of APPLY action, same as "-An"',
)

action_group.add_argument(
    "-A",
    "--apply",
    dest="action",
    action="store_const",
    const=Action.APPLY,
    help="APPLY (or re-APPLY) stashed configs",
)

action_group.add_argument(
    "-R",
    "--reverse",
    dest="action",
    action="store_const",
    const=Action.REVERSE,
    help="REVERSE stashed configs. This will remove all the symlinks",
)


def parse_options(args: Sequence[str]) -> Config:
    parsed = parser.parse_args(args)

    return Config(
        parsed.action,
        parsed.dry_run,
        parsed.verbose,
        parsed.source_dir,
        parsed.target_dir,
        parsed.lockfile,
        parsed.existing_file_policy,
        parsed.modules,
    )
