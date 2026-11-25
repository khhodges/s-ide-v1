"""Observational Gunicorn hooks; keep worker, preload and serving policy unchanged.

Only fixed stage names, process IDs and HTTP status codes are logged. Stack
snapshots contain frames, not local variables. No retries or recovery actions
are performed. Worker import/request snapshots are cancelled when their stage
completes. Never start a watchdog thread in the master before it forks.
"""
import faulthandler
import os
import sys
import threading


_DELAY_SECONDS = 30


def _stage(name):
    # Avoid depending on application logging configuration during app import.
    os.write(2, f"[startup] pid={os.getpid()} {name}\n".encode("ascii"))


def _arm():
    faulthandler.enable(file=sys.stderr, all_threads=True)
    faulthandler.dump_traceback_later(
        _DELAY_SECONDS, repeat=False, file=sys.stderr, exit=False)


def on_starting(server):
    _stage("master-starting; diagnostics enabled without a pre-fork watchdog")
    faulthandler.enable(file=sys.stderr, all_threads=True)


def when_ready(server):
    _stage("master-listening; application readiness not yet established")


def pre_fork(server, worker):
    _stage("worker-fork-starting")


def post_fork(server, worker):
    _stage("worker-forked; application-import-starting")
    _arm()


class _ReadinessLogging:
    def __init__(self, app):
        self.app = app
        self.claimed = False
        self.lock = threading.Lock()

    def __call__(self, environ, start_response):
        observe = False
        if environ.get("PATH_INFO") == "/" and environ.get("REQUEST_METHOD") in {"GET", "HEAD"}:
            with self.lock:
                if not self.claimed:
                    self.claimed = True
                    observe = True
        if not observe:
            return self.app(environ, start_response)
        _stage("first-root-request-starting")
        _arm()

        def response(status, headers, exc_info=None):
            # WSGI supplies the status; never log URL, headers, cookies or body.
            code = status.split(" ", 1)[0]
            _stage("first-root-response-headers status=" + (
                code if len(code) == 3 and code.isdecimal() else "unknown"))
            faulthandler.cancel_dump_traceback_later()
            return start_response(status, headers, exc_info)

        try:
            return self.app(environ, response)
        except BaseException:
            _stage("first-root-request-raised; traceback follows")
            faulthandler.dump_traceback(file=sys.stderr, all_threads=True)
            faulthandler.cancel_dump_traceback_later()
            raise


def post_worker_init(worker):
    faulthandler.cancel_dump_traceback_later()
    worker.wsgi = _ReadinessLogging(worker.wsgi)
    backend = sys.modules.get("server.app")
    if getattr(backend, "_ISOLATED_TEST_MODE", False):
        disabled = (getattr(backend, "_wukong_listener", None) is None
                    and getattr(backend, "_scheduler", None) is None)
        _stage("isolated-services-disabled" if disabled
               else "isolated-services-unexpectedly-active")
    _stage("application-loaded; waiting for first root response")
