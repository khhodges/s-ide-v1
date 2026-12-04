"""Temporary connection policy for the owner-approved two-board bring-up.

Restore this switch after the physical test and restore the secure connection
workflow. This is NOT a change to FPGA capabilities or image validation.
"""

BRIDGE_SECURITY_DISABLED = True

# Deliberately enumerate bridge transport/control routes. Do not bypass the
# general IDE token check: compilation, builds and other mutations keep it.
_OPEN_POST_PATHS = frozenset({
    "/hardware/wukong/" + name for name in (
        "bridge-status", "trace", "snapshot", "console", "command",
        "command-ack", "upload-ack", "boot-info", "halt-state",
        "skip-fault-completion", "recovery-authorization", "guarded-reload",
    )
}) | frozenset({
    "/api/boot-image/send-to-hardware",
    "/api/namespace-image/install",
    "/api/namespace-image/uart-prepare",
    "/api/namespace-image/uart-install",
    "/api/namespace-image/genesis-install",
    "/api/namespace-image/genesis-start",
    "/api/namespace-image/genesis-restart",
})


def open_bridge_request(path, method):
    return BRIDGE_SECURITY_DISABLED and (
        (method == "POST" and path in _OPEN_POST_PATHS)
        or (method == "GET" and path == "/hardware/wukong/command")
    )
