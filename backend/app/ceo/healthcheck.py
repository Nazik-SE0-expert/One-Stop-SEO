"""Container health check for the stand-alone worker: healthy if this host's worker beat in the last 3 minutes.

    python -m app.ceo.healthcheck   (exit code 0 = healthy)
"""
import socket
import sys
from datetime import timedelta

from .db import CeoSession
from .models import Heartbeat, now


def main() -> int:
    db = CeoSession()
    try:
        host = socket.gethostname()
        beats = [b for b in db.query(Heartbeat).all() if b.worker.startswith(host + ":")]
        return 0 if any(now() - b.beat_at < timedelta(minutes=3) for b in beats) else 1
    except Exception:  # noqa: BLE001 - database unreachable = unhealthy
        return 1
    finally:
        db.close()


if __name__ == "__main__":
    sys.exit(main())
