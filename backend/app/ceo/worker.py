"""Stand-alone AI CEO worker (for 24/7 operation on a server): python -m app.ceo.worker

Runs the scheduler loop until stopped. Safe to run next to the API (set CEO_WORKER_EMBEDDED=false there) and even
as several copies: job leases prevent double runs.
"""
import logging
import signal
import threading

from .db import init_ceo_db
from .jobs import loop


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    init_ceo_db()
    stop = threading.Event()
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            signal.signal(sig, lambda *_: stop.set())
        except (ValueError, OSError):
            pass
    loop("standalone", stop)


if __name__ == "__main__":
    main()
