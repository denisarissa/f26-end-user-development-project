#!/bin/bash
# Between two participants: filters and labels they made are removed, every message gets
# its original labels back (read state, stars, tabs, inbox/archive), deleted ones return.
set -eu
cd "$(dirname "$0")"
finish() {
  if [ "$?" -ne 0 ]; then printf '\nReset stopped. Show the error above to your assistant.\n'; fi
  if [ -t 0 ]; then printf '\nPress Enter to close this window.'; read -r ignored || true; fi
}
trap finish EXIT
account=$(.gmail-test/venv/bin/python -c 'import json; print(json.load(open(".gmail-test/account.json"))["account"])')
printf '\nTest Gmail account: %s\n\n' "$account"
.gmail-test/venv/bin/python gmail_reset.py --account "$account"
