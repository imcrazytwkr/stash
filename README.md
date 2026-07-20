[![license](https://img.shields.io/github/license/imcrazytwkr/stash)](LICENSE)

> :warning: **This software is under active development**
>
> While I am not planning to do force-pushes onto main, beware that breaking changes
> may be introduced at any moment before 1.0. Use untagged versions at your own risk.

Stash is a simpler reimplementation of [stow](https://www.gnu.org/software/stow/)
focused on a single usecase: linking dotfiles from your dotfiles repo into your
`$HOME` directory.

## Getting started

These instructions will get you a copy of the project up and running on your local machine
for regular usage (if you like to live dangerously), development and testing purposes.
Multi-user installation instructions useful mostly to package maintainers are also provided
in a later section.

### Prerequisites

Requires Python 3.12 because the tool generates relative symlinks only and `Path#relative_to`
([reference](https://docs.python.org/3/library/pathlib.html#pathlib.PurePath.relative_to))
is used to implement this. This is important to keep to allow for user renames and homedir
changes without putting users at risk of broken system after reboot. Stash has been tested
on Python versions 3.12-3.14. No external dependencies are required.

### Linking (local installation)

1. Clone the repo: `git clone 'https://github.com/imcrazytwkr/stash'`
2. Link the main binary:
    - Use make to link it to "$prefix/bin" directory: `make prefix="$HOME/.local" link`
    - Link manually wherever you want: `ln -s -T "$PWD/stash.py" '/some/directory/stash'`

### Global/multi-user installation

This section is mostly providing recommendations compared to strict rules.
Ideally this section is here for package maintainers who want to build
packages for their distros.

1. Clone the repo: `git clone 'https://github.com/imcrazytwkr/stash'`
2. Recursively copy its contents to `/opt/stash`:

```sh
mkdir /opt/stash
cp -r * /opt/stash/
```

3. Link the main binary: `ln -s -T '/opt/stash/stash.py' '/usr/bin/stash'`

## Usage

Simple usage:

1. Call `stash -P module...` to preview the changes the tool is going to make based
   on the current FS state.
2. Call `stash -A module...` to apply these changes.

`module...` here refers to one or more subdirectories of your dotfile repo that contain
actual configs with file tree within being exactly the same as you would expect to see
in the target dir (by default current user's `$HOME`) after the application.

### Useful options

- `--existing-file-policy` lets you control how stash would resolve potential conflicts:
  - `ERROR` (default) will just throw an error while logging full list of conflicts
  - `KEEP` will keep the existing files in-place
  - `OVERWRITE` will force-link the contents of the source modules and remove conflicting
    files from the target directory.
- If you want to revert everything, use `stash -R *` in the source dir. Implicit "revert
  everything" on receiving an empty module list is not implemented as a simple safety
  measure.

### Differences from stow

- Stash relies on a lockfile to persist the state of the links and currently applied packages.
- No `--adopt` option, stash is designed to work one way only. If you need this feature,
  run `stash --existing=ERROR -P module...` and manually work through the conflicts.
- `-R` option now stands for `--reverse` and will unlink requested modules.
- `--restow` is automatically implemented within the prepare stage of linking sequence.
- Folding is automatic and seems to be the most important feature of stash. Open
  a discussion or a feature request if you need this configurable.
- `--ignore` is not implemented because it is assumed that dotfiles directory is stored
  in some kind of VCS that has this feature
- `--defer` and `--override` are not implemented because their usage seems questionable
  for the usecase of linking dotfiles
- `--dotfiles` option is not currently implemented. It may arguably be useful. Feel free
  to open a pull request or a feature request if you need it.

### Corner cases

For now stash does not gracefully support removing a config file, moving a file between
modules, or renaming a file within a module while that file is currently applied
(tracked in the lockfile). Because the lockfile is validated as a whole, such drift in
a single module also blocks operations on unrelated modules. When this happens, stash
aborts with a `Detected N errors while parsing lockfile` error. As a band-aid fix,
you can remove `Linkfile.lock` to make stash usable. This is planned to be fixed in the
future.

## Configuration

The app does not support any kind of configuration at the moment. If you have an idea
in regard to why it may need any kind of configuration and, optionally, how to implement
it, open a discussion or a feature request.

## Redistribution

Feel free to package and re-distribute this small app however you want. I would
appreciate it if you could also include the link to this repository somewhere in
the package meta.

