#!/usr/bin/env python3
"""Test to reproduce executor shutdown hang on Windows."""

import time
import logging
from concurrent.futures import ProcessPoolExecutor, TimeoutError, as_completed
from pathlib import Path

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

def slow_parse(path_str):
    """Simulates a slow parse that might hang."""
    logger.info(f"Starting parse of {path_str}")
    time.sleep(15)  # Simulate slow parse
    logger.info(f"Finished parse of {path_str}")
    return path_str, {"status": "ok"}, None

def main():
    # Create fake jobs
    jobs = [(f"file_{i}.owl", f"file_{i}.owl") for i in range(10)]

    logger.info(f"Starting test with {len(jobs)} jobs")

    executor = ProcessPoolExecutor(max_workers=6)
    try:
        # Submit all jobs
        future_to_path = {
            executor.submit(slow_parse, job[0]): job[0]
            for job in jobs
        }

        logger.info(f"Submitted {len(future_to_path)} jobs")

        # Process with timeout
        completed = 0
        for future in as_completed(future_to_path, timeout=5):
            path_str = future_to_path[future]
            try:
                result = future.result(timeout=5)
                completed += 1
                logger.info(f"Completed {path_str} ({completed}/{len(jobs)})")
            except TimeoutError:
                logger.warning(f"Timeout on {path_str}")
                future.cancel()
            except Exception as e:
                logger.error(f"Error on {path_str}: {e}")

    except TimeoutError:
        logger.warning("Global timeout reached")

    finally:
        logger.info("Calling executor.shutdown(wait=False)")
        executor.shutdown(wait=False)
        logger.info("executor.shutdown returned")

    logger.info("Script ending")

if __name__ == "__main__":
    main()
