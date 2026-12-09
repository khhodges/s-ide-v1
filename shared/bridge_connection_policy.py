"""Shared connection policy for bridge pairing and token authorization.

BRIDGE_SECURITY_DISABLED is False in normal authenticated operation so bridge
telemetry, command polling, and hardware control require a paired board session
or configured REPORT_TOKEN, and physical targets bind to a verified board UID.
This is NOT a change to FPGA capabilities or image validation.
"""

BRIDGE_SECURITY_DISABLED = False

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
    "/api/namespace-image/genesis-query",
})


def open_bridge_request(path, method):
    return BRIDGE_SECURITY_DISABLED and (
        (method == "POST" and path in _OPEN_POST_PATHS)
        or (method == "GET" and path == "/hardware/wukong/command")
    )
