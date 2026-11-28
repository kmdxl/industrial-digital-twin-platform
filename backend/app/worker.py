from __future__ import annotations

import logging
import signal
import threading

from sqlalchemy import text

from app.config import get_settings
from app.database import build_engine


def main() -> None:
    settings = get_settings()
    logging.basicConfig(level=settings.log_level.upper(), format="%(asctime)s %(levelname)s %(name)s %(message)s")
    logger = logging.getLogger("idtp.worker")
    stop_event = threading.Event()
    signal.signal(signal.SIGTERM, lambda *_: stop_event.set())
    signal.signal(signal.SIGINT, lambda *_: stop_event.set())

    engine = build_engine(settings.database_url)
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        logger.info("Worker process ready; job queue execution is scheduled for M2 and remains idle in M0a.")
        while not stop_event.wait(20):
            with engine.connect() as connection:
                connection.execute(text("SELECT 1"))
    finally:
        engine.dispose()
        logger.info("Worker stopped cleanly.")


if __name__ == "__main__":
    main()
