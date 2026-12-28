#!/bin/bash
# Local development only. Run from the extracted folder, without sudo.
set -eu
umask 077
cd "$(dirname "$0")"
if [ ! -f manage.py ] || [ ! -f scripts/db ] || [ ! -f requirements-dev.txt ]; then
  echo "Extract the full AFA-LIMS-Mac ZIP and keep this launcher with manage.py."
  exit 1
fi
python_bin=""
for candidate in /Library/Frameworks/Python.framework/Versions/3.12/bin/python3.12 /opt/homebrew/bin/python3.12 /usr/local/bin/python3.12 python3.12; do
  if "$candidate" -c 'import sys; sys.exit(sys.version_info[:2] != (3,12))' 2>/dev/null; then
    python_bin=$candidate
    break
  fi
done
if [ -z "$python_bin" ]; then
  echo "Install the macOS Python 3.12 universal2 package from python.org, then run this launcher again."
  echo "https://www.python.org/downloads/release/python-31210/"
  exit 1
fi
unset PGHOST PGDATABASE PGUSER PGPORT PGSERVICE PGHOSTADDR PGOPTIONS DJANGO_SETTINGS_MODULE HTTPS_ONLY
export PGHOST="$PWD/.local" PGDATABASE=lims
port=${LIMS_PORT:-9000}
if [ ! -x .venv/bin/python ]; then
  echo "Creating AFA LIMS local Python environment..."
  "$python_bin" -m venv .venv
fi
if [ ! -f .venv/installed ] || [ requirements-dev.txt -nt .venv/installed ] || [ requirements.txt -nt .venv/installed ]; then
  echo "Installing dependencies. The first start requires internet access."
  .venv/bin/python -m pip install -r requirements-dev.txt
  .venv/bin/python -m pip check
  touch .venv/installed
fi
echo "Starting the private database..."
/bin/bash scripts/db
.venv/bin/python manage.py migrate --noinput
echo "Once the server starts, open http://127.0.0.1:$port/ in your browser."
echo "Keep Terminal open. Press Control+C to stop the web server."
exec .venv/bin/python manage.py runserver "127.0.0.1:$port" --insecure --noreload
