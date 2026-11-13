# Changes: OWL Property Handling Refinement

## Date: 2026-11-13
## Branch: fix-import-routing

## Summary
Removed `owl:DatatypeProperty` support and refined `owl:ObjectProperty` handling to ensure proper import/export with `rdfs:subPropertyOf` preservation.

## Changes Made

### 1. Removed owl:DatatypeProperty Support

**Files Modified:**
- `src/ontomonster/project_io.py`
- `src/ontomonster/exporter.py`

**Changes:**
- Removed `OWL.DatatypeProperty` from META set (line 46)
- Updated import logic to only accept `owl:ObjectProperty` (not DatatypeProperty)
- Updated error messages to reflect ObjectProperty-only support
- Removed DatatypeProperty from `_is_prop_term()` functions

**Rationale:**
All properties are now `owl:ObjectProperty`. Ranges can still be `xsd:string` or other datatypes, but the property itself is always an ObjectProperty.

### 2. rdfs:subPropertyOf Handling

**Files Modified:**
- `src/ontomonster/project_io.py` (already had rdfs:subPropertyOf in _DIRECT_PREDS)

**Status:**
- rdfs:subPropertyOf was already in the direct predicates list (line 448)
- Import correctly preserves rdfs:subPropertyOf as a relationship row
- No additional changes needed for import

### 3. Export Logic Refinement

**Files Modified:**
- `src/ontomonster/exporter.py` - `domain_ttl()` function

**Changes:**
1. Added `_is_object_property()` helper function to detect ObjectProperty terms
2. Modified term type detection:
   - If `rdf:type = owl:ObjectProperty`: export as `owl:ObjectProperty`
   - Otherwise: export as `owl:Class`
3. Added `PROP_META` set: `{"rdfs:subPropertyOf", "rdfs:domain", "rdfs:range"}`
4. Property metadata handling:
   - For ObjectProperty terms: export metadata as **direct triples**
   - For Class terms: export relations as **OWL restrictions** (existing behavior)

**Export Pattern for ObjectProperty:**
```turtle
ex:hasSpecificAuthor a owl:ObjectProperty ;
    rdfs:label "has specific author" ;
    rdfs:subPropertyOf cco:designated_by ;
    rdfs:domain ex:Document ;
    rdfs:range ex:Person ;
    skos:definition "A specific authorship relationship" .
```

**Export Pattern for Class (unchanged):**
```turtle
ex:Document a owl:Class ;
    rdfs:label "Document" ;
    rdfs:subClassOf cco:InformationContentEntity ;
    rdfs:subClassOf [ a owl:Restriction ;
        owl:onProperty ex:hasAuthor ;
        owl:someValuesFrom ex:Person
    ] .
```

## Testing

### Test File: `test_roundtrip_property.py`

**Test Coverage:**
1. ✓ Import ObjectProperty with all metadata
2. ✓ Preserve rdfs:subPropertyOf
3. ✓ Export as owl:ObjectProperty (not owl:Class)
4. ✓ Export metadata as direct triples (not restrictions)
5. ✓ Round-trip preserves all property characteristics

**Test Results:**
```
✓ ALL TESTS PASSED

Summary:
  - Import: ObjectProperty imported correctly with metadata
  - Export: ObjectProperty exported as owl:ObjectProperty (not owl:Class)
  - Metadata: rdfs:subPropertyOf, domain, range preserved as direct triples
  - No restrictions: Property has no restriction blank nodes
```

## Validation Requirements

### For owl:ObjectProperty Terms

**Required Fields:**
1. `rdf:type` = `owl:ObjectProperty` (imported and preserved)
2. `rdfs:label` (standard required field)
3. `skos:definition` (standard required field)
4. `rdfs:subPropertyOf` (must resolve to reference cache term)

**Optional Fields:**
- `rdfs:domain` (should resolve to a class)
- `rdfs:range` (should resolve to a class or datatype)
- Other annotation properties

### Export Validation

The export logic now:
1. Detects `rdf:type = owl:ObjectProperty` in term's relationships
2. Exports term as `owl:ObjectProperty` (not `owl:Class`)
3. Exports `rdfs:subPropertyOf`, `rdfs:domain`, `rdfs:range` as **direct triples**
4. Never wraps property metadata in OWL restrictions

## Files Modified

1. `src/ontomonster/project_io.py`
   - Lines 9-21: Updated docstring
   - Line 46: Removed OWL.DatatypeProperty from META
   - Lines 96-105: Updated is_entity() function
   - Lines 115-118: Updated error message
   - Lines 407-413: Updated _is_prop_term() function

2. `src/ontomonster/exporter.py`
   - Lines 318-324: Updated _is_prop_term() function
   - Lines 718-784: Completely refactored domain_ttl() function

## Test Files Created

1. `test_property_roundtrip.ttl` - Input test file with ObjectProperty
2. `test_roundtrip_property.py` - Automated validation script
3. `test_roundtrip_output.ttl` - Generated output (validated)

## Breaking Changes

**Removed Support:**
- `owl:DatatypeProperty` is no longer imported or exported
- Existing DatatypeProperty definitions must be converted to ObjectProperty

**Migration Path:**
If you have existing DatatypeProperty definitions:
1. Change `rdf:type owl:DatatypeProperty` to `rdf:type owl:ObjectProperty`
2. Keep `rdfs:range` pointing to datatype (e.g., `xsd:string`)
3. Properties work the same way, just with different rdf:type

## Verification Commands

```bash
# Run round-trip test
python test_roundtrip_property.py

# Check for DatatypeProperty references (should find none in code)
grep -r "DatatypeProperty" src/ontomonster/*.py

# Verify export structure
python -c "from pathlib import Path; from rdflib import Graph; g = Graph(); g.parse('test_roundtrip_output.ttl'); print(g.serialize(format='turtle'))"
```

## Notes

- `rdfs:subPropertyOf` is correctly imported and exported
- Property metadata uses standard OWL pattern (direct triples)
- No validation errors from rdflib
- Round-trip preserves all semantic information
