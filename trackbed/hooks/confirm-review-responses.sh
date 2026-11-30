#!/bin/bash
source "${CLAUDE_PLUGIN_ROOT}/hooks/lib/run-safety-hook.sh" confirm-review-responses "git command parser" || exit 2
