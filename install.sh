#!/bin/sh
# Compatibility entry point; follows the same project-selection installer.
if [ -n "${ZSH_VERSION:-}" ]; then
    eval '_devthread_source_path=${(%):-%N}'
else
    _devthread_source_path="${BASH_SOURCE:-$0}"
fi
_devthread_source_root="$(CDPATH= cd -- "$(dirname -- "$_devthread_source_path")" && pwd)"
python3 "$_devthread_source_root/devthread" install "$@"
