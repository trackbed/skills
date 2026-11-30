#!/bin/bash
source "${CLAUDE_PLUGIN_ROOT}/hooks/lib/run-safety-hook.sh" block-rm-rf "command parser" || exit 2
