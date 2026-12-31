"""Run the owner gateway's durable job worker as a separate process."""
import logging
import signal
import sqlite3
import time

from .runtime import create_runtime

_LOG = logging.getLogger(__name__)


def run_worker(runtime, stopping, *, sleep=time.sleep):
    delay = 1
    heartbeat = getattr(runtime, 'worker_heartbeat', None)
    try:
        while not stopping():
            try:
                if heartbeat is not None:
                    heartbeat.pulse()
                processed = runtime.run_one()
                if heartbeat is not None:
                    heartbeat.pulse()
            except sqlite3.OperationalError as error:
                primary = getattr(error, 'sqlite_errorcode', 0) & 255
                if primary not in (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED):
                    raise
                _LOG.warning('Job database busy; pausing worker')
                if not stopping():
                    sleep(delay)
                delay = min(delay * 2, 8)
            else:
                delay = 1
                if not processed and not stopping():
                    sleep(delay)
    finally:
        if heartbeat is not None:
            try:
                heartbeat.stop()
            except sqlite3.Error:
                # Readiness expires naturally if the database cannot be updated at shutdown.
                _LOG.warning('Worker shutdown progress cleanup unavailable')


def main():
    logging.basicConfig(level=logging.INFO, format='%(levelname)s: %(message)s')
    stopped = False

    def request_stop(*_):
        nonlocal stopped
        stopped = True

    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, request_stop)
    try:
        runtime = create_runtime()
    except Exception:
        _LOG.error('Worker initialization failed; check staging configuration and database access')
        return 2
    _LOG.info('Job worker started')
    try:
        run_worker(runtime, lambda: stopped)
    except Exception:
        _LOG.error('Job worker stopped due to an unexpected error')
        return 1
    _LOG.info('Job worker stopped')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
