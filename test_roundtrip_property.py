#!/usr/bin/env python3
"""Test import/export round-trip for OWL ObjectProperty with subPropertyOf."""

import sys
import json
from pathlib import Path

# Add src to path
sys.path.insert(0, str(Path(__file__).parent / "src"))

from ontomonster.project_io import import_project_from_text, project_to_turtle
from rdflib import Graph, Namespace, RDF, RDFS, OWL

def test_property_roundtrip():
    """Test that ObjectProperty with subPropertyOf survives round-trip."""

    # Read test file
    test_file = Path(__file__).parent / "test_property_roundtrip.ttl"
    text = test_file.read_text()

    print("=" * 80)
    print("STEP 1: Import TTL to project JSON")
    print("=" * 80)

    # Import
    project = import_project_from_text(text)

    if "error" in project:
        print(f"ERROR: {project['error']}")
        return False

    print(f"Project prefix: {project.get('prefix')}")
    print(f"Project IRI: {project.get('iri')}")
    print(f"Terms: {len(project.get('terms', []))}")
    print()

    # Find the property term
    prop_term = None
    for t in project.get("terms", []):
        if t["name"] == "hasSpecificAuthor":
            prop_term = t
            break

    if not prop_term:
        print("ERROR: hasSpecificAuthor property not found in imported terms")
        return False

    print("Found property term: hasSpecificAuthor")
    print("Children:")
    for c in prop_term.get("children", []):
        print(f"  {c.get('pred')}: {c.get('val')}")
    print()

    # Check for required fields
    has_type = any(c.get("pred") == "rdf:type" and "ObjectProperty" in c.get("val", "")
                   for c in prop_term.get("children", []))
    has_subprop = any(c.get("pred") == "rdfs:subPropertyOf"
                      for c in prop_term.get("children", []))
    has_domain = any(c.get("pred") == "rdfs:domain"
                     for c in prop_term.get("children", []))
    has_range = any(c.get("pred") == "rdfs:range"
                    for c in prop_term.get("children", []))

    print("Import validation:")
    print(f"  ✓ Has rdf:type owl:ObjectProperty: {has_type}")
    print(f"  ✓ Has rdfs:subPropertyOf: {has_subprop}")
    print(f"  ✓ Has rdfs:domain: {has_domain}")
    print(f"  ✓ Has rdfs:range: {has_range}")

    if not all([has_type, has_subprop, has_domain, has_range]):
        print("ERROR: Missing required fields")
        return False

    print()
    print("=" * 80)
    print("STEP 2: Export project back to TTL")
    print("=" * 80)

    # Export back to TTL
    output_ttl = project_to_turtle(project)

    # Save for inspection
    output_file = Path(__file__).parent / "test_roundtrip_output.ttl"
    output_file.write_text(output_ttl)
    print(f"Output written to: {output_file}")
    print()

    print("=" * 80)
    print("STEP 3: Validate output TTL structure")
    print("=" * 80)

    # Parse output with rdflib
    g = Graph()
    g.parse(data=output_ttl, format="turtle")

    EX = Namespace("http://example.org/test/")
    CCO = Namespace("http://www.ontologyrepository.com/CommonCoreOntologies/")

    prop_uri = EX.hasSpecificAuthor

    # Check that property is correctly typed
    types = list(g.objects(prop_uri, RDF.type))
    is_object_prop = OWL.ObjectProperty in types
    is_class = OWL.Class in types

    print(f"Property types in output: {[str(t) for t in types]}")
    print(f"  ✓ Is ObjectProperty: {is_object_prop}")
    print(f"  ✗ Is Class (should be False): {is_class}")

    if not is_object_prop:
        print("ERROR: Property not exported as owl:ObjectProperty")
        return False

    if is_class:
        print("ERROR: Property incorrectly exported as owl:Class")
        return False

    # Check subPropertyOf is preserved as direct triple
    subprops = list(g.objects(prop_uri, RDFS.subPropertyOf))
    print(f"\nrdfs:subPropertyOf values: {[str(s) for s in subprops]}")

    if not subprops:
        print("ERROR: rdfs:subPropertyOf not preserved")
        return False

    # Check domain and range are direct triples
    domains = list(g.objects(prop_uri, RDFS.domain))
    ranges = list(g.objects(prop_uri, RDFS.range))

    print(f"rdfs:domain values: {[str(d) for d in domains]}")
    print(f"rdfs:range values: {[str(r) for r in ranges]}")

    if not domains:
        print("ERROR: rdfs:domain not preserved")
        return False

    if not ranges:
        print("ERROR: rdfs:range not preserved")
        return False

    # Check that no restriction blank nodes are attached to the property
    restrictions = list(g.objects(prop_uri, RDFS.subClassOf))
    if restrictions:
        print(f"\nWARNING: Found unexpected rdfs:subClassOf on property: {restrictions}")
        print("  Properties should not have restrictions")
        return False

    print()
    print("=" * 80)
    print("✓ ALL TESTS PASSED")
    print("=" * 80)
    print()
    print("Summary:")
    print("  - Import: ObjectProperty imported correctly with metadata")
    print("  - Export: ObjectProperty exported as owl:ObjectProperty (not owl:Class)")
    print("  - Metadata: rdfs:subPropertyOf, domain, range preserved as direct triples")
    print("  - No restrictions: Property has no restriction blank nodes")

    return True

if __name__ == "__main__":
    success = test_property_roundtrip()
    sys.exit(0 if success else 1)
