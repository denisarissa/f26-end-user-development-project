#!/bin/bash
set -eu
cd "$(dirname "$0")"
finish() {
  result=$?
  if [ "$result" -ne 0 ]; then
    printf '\nImport stopped. Keep the checkpoint and show the error above to your assistant.\n'
  fi
  if [ -t 0 ]; then
    printf '\nPress Enter to close this window.'
    read -r ignored || true
  fi
}
trap finish EXIT
if [ ! -x .gmail-test/venv/bin/python ]; then
  python3 -m venv .gmail-test/venv
fi
if ! .gmail-test/venv/bin/python -c 'import googleapiclient.discovery; import google_auth_oauthlib.flow; import google.auth.transport.requests' 2>/dev/null; then
  .gmail-test/venv/bin/python -m pip install -r gmail-import-requirements.txt
fi
account=$(.gmail-test/venv/bin/python -c 'import json; print(json.load(open(".gmail-test/account.json"))["account"])')
printf '\nTest Gmail account: %s\nChoose this exact account in the Google sign-in window.\n\n' "$account"
.gmail-test/venv/bin/python gmail_import.py --apply --account "$account" --limit 25
