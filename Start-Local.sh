#!/bin/bash
# Run from the VS Code terminal in the original AFA-LIMS directory.
set -eu
umask 077
if [ ! -f manage.py ] || [ ! -f scripts/db ]; then
  echo 'Open the folder containing manage.py in VS Code and start a new terminal.'
  exit 1
fi
if [ ! -x .venv/bin/python ]; then
  echo 'This repair requires the installed .venv in the current AFA-LIMS folder.'
  exit 1
fi
unset PGDATABASE PGUSER PGHOSTADDR PGPORT PGOPTIONS PGSERVICE DJANGO_SETTINGS_MODULE HTTPS_ONLY
export PGDATABASE=lims
# Stable short socket path, unique to this local project. Keep PGDATA untouched.
id=$(.venv/bin/python -c 'import hashlib,os; print(hashlib.sha256(os.getcwdb()).hexdigest()[:16])')
export PGHOST="$HOME/.afa-$id"
mkdir -p "$PGHOST" .local
if [ -L "$PGHOST" ] || [ ! -O "$PGHOST" ]; then
  echo 'Expected a private directory owned by the current user.'
  exit 1
fi
chmod 700 "$PGHOST"
# The original helper builds PGHOST from the long project path.
# Render a local copy with the socket supplied above, leaving scripts/db intact.
sed 's|PGHOST="$PWD/.local"|PGHOST="$PGHOST"|' scripts/db > .local/db-short
if ! grep -Fq 'PGHOST="$PGHOST"' .local/db-short; then
  echo 'Unexpected database script version. No database changes made.'
  exit 1
fi
if ! bash .local/db-short; then
  echo 'Database setup stopped. Check the latest lines with tail -n 10 .local/server.log'
  exit 1
fi
.venv/bin/python manage.py migrate --noinput
echo 'Keep Terminal open. Use Control+C to stop the web server.'
exec .venv/bin/python manage.py runserver "127.0.0.1:${LIMS_PORT:-9000}" --insecure --noreload
