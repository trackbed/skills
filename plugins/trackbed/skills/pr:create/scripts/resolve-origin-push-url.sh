#!/usr/bin/env bash
#
# Print the one URL that a push to origin uses, as ORIGIN_PUSH_URL=<quoted URL>.
#
# Read-only. Exits 1 when origin has several push URLs, an unsupported transport,
# credentials inside the URL, or remote-helper syntax, so a caller never pushes
# to, or prints, a destination it did not check.
# Tests: trackbed/tests/pr-create-guidance.bats

set -euo pipefail

SCRIPT_LIB=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../../../scripts/lib" && pwd -P)

# The assignment is kept as agent state, so --strict refuses URLs that carry credentials or run a command.
ORIGIN_PUSH_URL=$(python3 "$SCRIPT_LIB/push_endpoint.py" --strict origin) || {
  echo "Stop before publishing an existing branch." >&2
  exit 1
}
printf 'ORIGIN_PUSH_URL=%q\n' "$ORIGIN_PUSH_URL"
