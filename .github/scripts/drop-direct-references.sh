#!/usr/bin/env bash
# Remove the extras PyPI will not accept from a pyproject.toml, in place.
#
# Usage: drop-direct-references.sh PYPROJECT
#
# PyPI refuses an upload whose metadata points at a URL ("400 Can't have direct
# dependency"), even in an optional extra. That is what stopped v0.10.0,
# v1.10.14 and v1.11.0 from being published. An extra pinned to a git tag works
# for an install from a checkout or from the git URL, so it stays in the
# repository and is dropped only from the copy that is built for PyPI.
#
# Exits 1 if a direct reference is left, so a new one written some other way
# stops the publish here with a reason instead of at the upload.
set -euo pipefail

file="${1:?usage: drop-direct-references.sh PYPROJECT}"

sed -i -E '/^[A-Za-z0-9_.-]+ = \["[^"]+ @ [a-z+]+:[^"]*"\]/d' "$file"

if grep -nE '^[^#]*"[^"]+ @ [a-z+]+:' "$file"; then
  echo "a direct reference is left in $file; PyPI will refuse the upload" >&2
  exit 1
fi
