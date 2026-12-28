#!/bin/bash
set -eu
cd "$(dirname "$0")"
for python_bin in python3.12 /Library/Frameworks/Python.framework/Versions/3.12/bin/python3.12 /opt/homebrew/bin/python3.12 /usr/local/bin/python3.12 python3; do
  if "$python_bin" -c 'import sys; sys.exit(sys.version_info[:2] != (3,12))' 2>/dev/null; then
    exec "$python_bin" -I launch.py "$@"
  fi
done
echo "Install Python 3.12 with venv and pip, then reopen LIMS."
exit 1
