"""Stand-alone worker: `python -m app.jobs.worker` (use when EMBEDDED_WORKER=false, e.g. a Render background worker)."""
import logging
import signal
import threading

from app.core.config import get_settings
from app.jobs import handlers  # noqa: F401
from app.jobs.queue import worker_loop

if __name__ == "__main__":
    logging.basicConfig(level=get_settings().LOG_LEVEL)
    stop = threading.Event()
    signal.signal(signal.SIGTERM, lambda *a: stop.set())
    signal.signal(signal.SIGINT, lambda *a: stop.set())
    worker_loop(stop)
