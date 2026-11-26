#!/usr/bin/env bash
set -euo pipefail
# Reuse the existing isolated copies of all writable IDE state.
CHURCH_E2E_SETUP_SCRIPT="$(cd "$(dirname "$0")" && pwd)/prepare_named_tuple_test_context.py" \
    bash "$(dirname "$0")/run-task3430-e2e.sh" tests/e2e/named_tuples.spec.js
