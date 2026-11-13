# SHACL Performance Fix Implementation Plan

## Changes Overview
1. Pre-flight check in exporter.py
2. Scan check (validator.py does not exist - skip this)
3. Safety net in SHACL generation
4. Non-blocking async handlers in app.py
5. Logging configuration fixes
6. Prefix optimization in exporter.py
7. Reference upload logging in refcache.py/ontology_loader.py

## Files to Modify
- src/ontomonster/exporter.py (pre-flight, safety net, prefixes)
- src/ontomonster/app.py (async handlers, logging)
- src/ontomonster/__main__.py (logging)
- src/ontomonster/refcache.py (reference upload logging)
- src/ontomonster/ontology_loader.py (parse time logging)
- CHANGELOG.md (under 1.0.0 Unreleased)

## Testing Plan
1. 360 terms + 1 dangling parent
2. 720 terms consolidate
3. Bare predicate
4. Clean org
5. During export GET /api/refcache/progress
6. Normal export log check
7. Exported LinkML prefix check
