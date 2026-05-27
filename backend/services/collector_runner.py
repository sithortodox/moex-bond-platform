import logging
import time
import sys

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("collector_runner")


def main():
    from backend.services.collector import (
        collect_current_snapshot,
        enrich_descriptions,
        collect_history_all_boards,
        compute_aggregates,
    )

    log.info("=== Collector starting ===")

    log.info("Step 1: Current snapshot...")
    try:
        collect_current_snapshot()
    except Exception as e:
        log.error("Snapshot failed: %s", e)

    log.info("Step 2: Enrich descriptions (first 100)...")
    try:
        enrich_descriptions(limit=100)
    except Exception as e:
        log.error("Enrich failed: %s", e)

    log.info("Step 3: Historical data (from 2013)...")
    try:
        collect_history_all_boards(from_date="2013-03-25")
    except Exception as e:
        log.error("History failed: %s", e)

    log.info("Step 4: Compute aggregates...")
    try:
        compute_aggregates()
    except Exception as e:
        log.error("Aggregates failed: %s", e)

    log.info("=== Collector done ===")


if __name__ == "__main__":
    main()
