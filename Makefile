mkfile_dir := $(patsubst %/,%,$(dir $(abspath $(lastword $(MAKEFILE_LIST)))))

prefix = ${HOME}/.local

.PHONY: clean format link

clean:
	git clean -d -f -x

format:
	find '$(mkfile_dir)' -type f -iname '*.py' -print0 | xargs -0 black

link:
	install -dm755 '$(prefix)/bin'
	ln -s -T '$(mkfile_dir)/stash.py' '$(prefix)/bin/stash'
