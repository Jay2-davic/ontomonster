#!/usr/bin/env python3
"""Test script to parse cto.owl and diagnose the HTML literal error."""

import sys
import time
import logging
from pathlib import Path

# Set up logging to see what's happening
logging.basicConfig(
    level=logging.DEBUG,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)

logger = logging.getLogger(__name__)

def main():
    cto_path = Path(r"C:\Users\jimenez45\Documents\Git\reference-ontologies\reference_ontos\cto.owl")

    if not cto_path.exists():
        logger.error(f"File not found: {cto_path}")
        return 1

    logger.info(f"File size: {cto_path.stat().st_size / (1024*1024):.2f} MB")

    # Test 1: Can we read the file?
    logger.info("Test 1: Reading file...")
    try:
        raw = cto_path.read_bytes()
        logger.info(f"Successfully read {len(raw)} bytes")

        # Check if it's OWL/XML
        head = raw[:4096].decode('utf-8', errors='ignore')
        is_owlxml = ("<Ontology" in head and "xmlns=" in head and
                     ("/owl#" in head or "/OWL#" in head) and "<rdf:RDF" not in head)
        logger.info(f"Is OWL/XML: {is_owlxml}")
    except Exception as e:
        logger.error(f"Failed to read file: {e}")
        return 1

    # Test 2: Try with our custom OWL/XML parser
    if is_owlxml:
        logger.info("Test 2: Parsing with custom OWL/XML parser...")
        try:
            sys.path.insert(0, str(Path(__file__).parent / 'src'))
            from ontomonster.ontology_loader import owlxml_to_graph

            t0 = time.time()
            g = owlxml_to_graph(cto_path)
            elapsed = time.time() - t0

            logger.info(f"Successfully parsed with OWL/XML parser in {elapsed:.2f}s")
            logger.info(f"Graph has {len(g)} triples")
        except Exception as e:
            logger.error(f"OWL/XML parse failed: {e}", exc_info=True)

    # Test 3: Try with rdflib
    logger.info("Test 3: Parsing with rdflib...")
    try:
        from rdflib import Graph

        g = Graph()
        t0 = time.time()
        logger.info("Starting rdflib parse...")

        # Try xml format first
        g.parse(cto_path.as_posix(), format='xml')

        elapsed = time.time() - t0
        logger.info(f"Successfully parsed with rdflib in {elapsed:.2f}s")
        logger.info(f"Graph has {len(g)} triples")

        # Show some stats
        from rdflib import RDF, RDFS, OWL
        classes = list(g.subjects(RDF.type, OWL.Class))
        props = list(g.subjects(RDF.type, OWL.ObjectProperty))
        logger.info(f"Found {len(classes)} classes")
        logger.info(f"Found {len(props)} properties")

    except Exception as e:
        logger.error(f"rdflib parse failed: {e}", exc_info=True)
        logger.error(f"Error type: {type(e).__name__}")

    # Test 4: Use the full ontology_loader._load_graph
    logger.info("Test 4: Using ontology_loader._load_graph...")
    try:
        sys.path.insert(0, str(Path(__file__).parent / 'src'))
        from ontomonster.ontology_loader import _load_graph

        t0 = time.time()
        g = _load_graph(cto_path, "cto.owl")
        elapsed = time.time() - t0

        logger.info(f"Successfully parsed with _load_graph in {elapsed:.2f}s")
        logger.info(f"Graph has {len(g)} triples")
    except Exception as e:
        logger.error(f"_load_graph failed: {e}", exc_info=True)

    logger.info("All tests completed!")
    return 0

if __name__ == "__main__":
    sys.exit(main())
