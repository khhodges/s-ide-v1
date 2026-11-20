#!/bin/bash
set -e

echo "Post-merge environment setup: complete (no dependencies to install)"

# A reviewed preparation may survive unrelated additive catalog changes, but
# never certify an image release. The read-only classifier checks every parent,
# actual bytes, selected approvals, image provenance, and executable policy.
# Admission is separate from environment setup. A failed or unavailable check
# must stop ALL optional replay/publication steps below, not fail setup itself.
# The standalone checker retains its nonzero exit status for release gates.
if ! python3 scripts/check_post_merge_namespace.py; then
    echo "post-merge: image admission NOT APPROVED; publication blocked. Selection replay, GitHub sync, and completion recording skipped. Review the diagnostics above; no image repair was attempted." >&2
    echo "Post-merge environment setup succeeded; image admission remains blocked."
    exit 0
fi

# Use a file lock so concurrent post-merge runs (rapid back-to-back task
# merges) queue rather than racing on .git/config.lock — which caused the
# 90 s timeout when two merges landed simultaneously.
# Validate before any replay: rejected merges must not import the live server
# or mutate environment-local selections.
python3 -m server.wukong_callhome_selection
python3 -m server.alice_mallory_thread_selection

LOCK_FILE="/tmp/church-post-merge.lock"

(
    flock -w 30 9 || { echo "post-merge: lock wait timed out — skipping GitHub sync"; exit 0; }

    # Push to GitHub so the mirror never goes stale.
    # Requires GITHUB_PAT secret — see scripts/sync-to-github.sh for details.
    bash scripts/sync-to-github.sh || true

) 9>"$LOCK_FILE"

# Record task completion in the cost-tracking table and update task status.
# TASK_ID and TASK_TITLE are passed safely via environment — no shell injection.
DB="server/church_machine.db"
if [ -f "$DB" ]; then
    export REPORT_DB="$DB"
    python3 - <<'PYEOF'
import os, sys
sys.path.insert(0, 'server')
db   = os.environ.get('REPORT_DB', 'server/church_machine.db')
task = os.environ.get('TASK_ID',    'task-merge')
title = os.environ.get('TASK_TITLE', '')
try:
    from daily_report import record_task_run, update_task_status
    record_task_run(db, event_type='task_merge', note=task)
    if task and task != 'task-merge':
        update_task_status(db, task, title or task, 'COMPLETED')
    print('Cost tracking: recorded task merge for', task)
except Exception as e:
    print('Cost tracking warning:', e)
PYEOF
fi
