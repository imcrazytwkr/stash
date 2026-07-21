# Regression

- [x] Refold on revert: this would keep reverts consistent with applies
- [x] Unfold a folded directory when a second module adds files under it
- [x] Remove now-empty parent directories after unstow
- [x] Foreign symlink inside a descended module directory crashes apply (resolve_file asserts on the unrecognized symlink)

# Architectural decisions

- [x] Relax lockfile validation to tolerate config moves/deletes

# Test coverage

- [x] Source-symlink-escapes-module lockfile validation
