#!/bin/bash
# Puts Bill Ahead online on PythonAnywhere, or updates it. Run it in a Bash console there.
# Your data lives in ~/billahead-data, outside the code, so updating never touches it.
set -euo pipefail

code="$(cd "$(dirname "$0")/.." && pwd)"
data="$HOME/billahead-data"
wsgi=("${WSGI_FOLDER:-/var/www}"/*_wsgi.py)

if [ ! -f "${wsgi[0]}" ]; then
  echo "There is no web app yet. On the Web tab, choose: Add a new web app, Next, Manual configuration, Python 3.13."
  echo "Then run this command again."
  exit 1
fi
if [ "${#wsgi[@]}" -gt 1 ]; then
  echo "You have more than one web app, so this script can't tell which to use. Nothing was changed."
  exit 1
fi

git -C "$code" pull --ff-only
python3.13 -m pip install --user --quiet -r "$code/requirements.txt"
mkdir -p "$data"

if ! grep -q "Bill Ahead" "${wsgi[0]}"; then
  cp "${wsgi[0]}" "$data/previous_wsgi.py"
fi
cat > "${wsgi[0]}" <<PYTHON
# Bill Ahead. Written by deploy/pythonanywhere.sh. Saving this file restarts the app.
import os
import sys

os.environ["BILLAHEAD_DB"] = "$data/billahead.db"
sys.path.insert(0, "$code")

from wsgi import app as application  # noqa
PYTHON

site="$(basename "${wsgi[0]}" _wsgi.py)"
echo
echo "Done. Your app is at https://${site//_/.}"
