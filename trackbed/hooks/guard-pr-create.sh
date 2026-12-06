#!/bin/bash
source "${CLAUDE_PLUGIN_ROOT}/hooks/lib/run-safety-hook.sh" guard-pr-create "Pull Request publish guard" || exit 2
