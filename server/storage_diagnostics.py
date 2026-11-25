"""Value-free, single-line diagnostics for official-library storage operations."""
from contextlib import contextmanager
import json
import logging
import os
import re
import time
import uuid


_logger = logging.getLogger(__name__)
_STAGES = frozenset({
    "client-init", "bucket-resolution", "head-metadata", "head-read",
    "head-write", "snapshot-exists", "snapshot-read", "snapshot-write",
    "admission", "durable-save",
})


def _symbol(value):
    # Never include exception messages, URLs, source lines, locals or full paths.
    return re.sub(r"[^A-Za-z0-9_.<>-]", "_", value)[:64]


def _failure(exc):
    chain, seen = [], set()
    while exc is not None and id(exc) not in seen and len(chain) < 4:
        seen.add(id(exc))
        frames = []
        tb = exc.__traceback__
        while tb is not None:
            code = tb.tb_frame.f_code
            frames.append({
                "file": _symbol(os.path.basename(code.co_filename)),
                "function": _symbol(code.co_name),
                "line": tb.tb_lineno,
            })
            tb = tb.tb_next
        chain.append({"type": _symbol(type(exc).__name__), "frames": frames[-6:]})
        exc = exc.__cause__ or (
            None if exc.__suppress_context__ else exc.__context__)
    return chain


def storage_failure(stage, exc):
    """Replace raw exception logging at the request boundary with safe fields."""
    if stage not in _STAGES:
        raise ValueError("Unknown storage diagnostic stage")
    _logger.error("[official-storage] %s", json.dumps(dict(
        stage=stage, outcome="failed", pid=os.getpid(), errors=_failure(exc)),
        separators=(",", ":")))


@contextmanager
def storage_step(stage, *, missing=()):
    """Observe one existing operation, without retries or exception substitution."""
    if stage not in _STAGES:
        raise ValueError("Unknown storage diagnostic stage")
    token = uuid.uuid4().hex[:12]
    started = time.monotonic()

    def emit(outcome, **fields):
        record = dict(stage=stage, operation=token, outcome=outcome, pid=os.getpid())
        record.update(fields)
        # One bounded line survives telemetry that cuts off multiline tracebacks.
        _logger.warning("[official-storage] %s", json.dumps(record, separators=(",", ":")))

    emit("started")
    try:
        yield
    except Exception as exc:
        elapsed = round((time.monotonic() - started) * 1000)
        if isinstance(exc, missing):
            emit("missing", elapsed_ms=elapsed)
        else:
            emit("failed", elapsed_ms=elapsed, errors=_failure(exc))
        raise
    else:
        emit("completed", elapsed_ms=round((time.monotonic() - started) * 1000))
