#!/usr/bin/env python3
"""Test script to parse zfs.owl in isolation to diagnose hang."""

import sys
import time
import signal
import logging
from pathlib import Path

# Set up logging to see what's happening
logging.basicConfig(
    level=logging.DEBUG,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)

logger = logging.getLogger(__name__)

# Add timeout handler
class TimeoutError(Exception):
    pass

def timeout_handler(signum, frame):
    raise TimeoutError("Parse timed out after 60 seconds")

def main():
    zfs_path = Path(r"C:\Users\jimenez45\Documents\Git\reference-ontologies\reference_ontos\zfs.owl")

    if not zfs_path.exists():
        logger.error(f"File not found: {zfs_path}")
        return 1

    logger.info(f"File size: {zfs_path.stat().st_size / (1024*1024):.2f} MB")

    # Test 1: Can we read the file?
    logger.info("Test 1: Reading file...")
    try:
        raw = zfs_path.read_bytes()
        logger.info(f"Successfully read {len(raw)} bytes")
    except Exception as e:
        logger.error(f"Failed to read file: {e}")
        return 1

    # Test 2: Try to parse with rdflib (XML format)
    logger.info("Test 2: Parsing with rdflib (xml format)...")
    try:
        from rdflib import Graph

        # Set alarm for 60 seconds (Unix only)
        # On Windows, we'll use a different approach
        if sys.platform != 'win32':
            signal.signal(signal.SIGALRM, timeout_handler)
            signal.alarm(60)

        g = Graph()
        t0 = time.time()
        logger.info("Starting parse...")

        # Try to parse the file
        g.parse(zfs_path.as_posix(), format='xml')

        elapsed = time.time() - t0

        if sys.platform != 'win32':
            signal.alarm(0)  # Cancel alarm

        logger.info(f"Successfully parsed in {elapsed:.2f}s")
        logger.info(f"Graph has {len(g)} triples")

        # Show some stats
        from rdflib import RDF, RDFS, OWL
        classes = list(g.subjects(RDF.type, OWL.Class))
        props = list(g.subjects(RDF.type, OWL.ObjectProperty))
        logger.info(f"Found {len(classes)} classes")
        logger.info(f"Found {len(props)} properties")

    except TimeoutError:
        logger.error("Parse timed out after 60 seconds - this is the hang!")
        return 1
    except Exception as e:
        logger.error(f"Parse failed with exception: {e}", exc_info=True)
        return 1

    # Test 3: Try with different format
    logger.info("Test 3: Parsing with format auto-detection...")
    try:
        g2 = Graph()
        t0 = time.time()
        g2.parse(str(zfs_path))
        elapsed = time.time() - t0
        logger.info(f"Auto-detection parse took {elapsed:.2f}s")
    except Exception as e:
        logger.error(f"Auto-detection parse failed: {e}")

    logger.info("All tests completed successfully!")
    return 0

if __name__ == "__main__":
    sys.exit(main())
