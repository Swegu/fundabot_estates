import logging
import time

from app import db, funda, notifier
from app.config import Config

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
logger = logging.getLogger("main")


def run_once(cfg: Config, first_run: bool) -> None:
    listings = funda.parse(funda.fetch(cfg))
    matched = [l for l in listings if funda.passes_filters(cfg, l)]
    logger.info("Fetched %d listings, %d pass filters", len(listings), len(matched))

    new_count = 0
    for listing in matched:
        if db.is_new(cfg.DB_PATH, listing["url"]):
            db.mark_seen(cfg.DB_PATH, listing)
            new_count += 1
            if not first_run or cfg.NOTIFY_ON_FIRST_RUN:
                notifier.send(cfg, listing)

    if first_run and not cfg.NOTIFY_ON_FIRST_RUN:
        logger.info("First run: seeded %d listings silently", new_count)
    else:
        logger.info("%d new listing(s) notified", new_count)


def main() -> None:
    cfg = Config()
    db.init(cfg.DB_PATH)
    first_run = not db.is_seeded(cfg.DB_PATH)

    while True:
        try:
            run_once(cfg, first_run)
            first_run = False
        except Exception:
            logger.exception("Scrape cycle failed, will retry next interval")
        time.sleep(cfg.POLL_INTERVAL_SECONDS)


if __name__ == "__main__":
    main()
