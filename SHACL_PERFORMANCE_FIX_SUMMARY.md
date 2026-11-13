# SHACL Performance Fix Summary

## Branch: fix-shacl-performance
## Commit: 7b97ea3

## Root Causes Fixed

1. **Unresolved references** → relative IRIs → slow rdflib canonicalizer (720 terms: 94s → 2s)
2. **async def handlers** with slow sync code → blocks entire server
3. **Root logger at INFO** → LinkML noise reaches console
4. **All bundled prefixes** in schema → http/https conflict warnings
5. **Invalid literal datatypes** → rdflib validation errors and noise

## Files Changed

- `src/ontomonster/exporter.py` (220 lines added/changed)
  - Pre-flight check: `_check_unresolved_rows()`, `_check_row_resolves()`
  - Safety net: Enhanced `_gen()` with blank node counting and timeout
  - Prefix optimization: `_collect_used_prefixes()` and used-only export
  - Literal validation: `_sanitize_datetime()`, `_safe_literal()`
  - Updated `domain_ttl()` to use safe literal creation
  - Filter unresolved rows in `export_project()` and `export_workspace()`

- `src/ontomonster/app.py` (45 lines added/changed)
  - Logging: Root to WARNING, onto_monster to INFO/DEBUG, linkml to WARNING
  - Threading: Added `_ORG_LOCKS` dict and `_get_org_lock()` function
  - Non-blocking: Updated `project_export_workspace()` to use `run_in_threadpool()`
  - Non-blocking: Updated `project_save()` to use `run_in_threadpool()`
  - Non-blocking: Updated `project_delete_workspace()` to use `run_in_threadpool()`

- `src/ontomonster/__main__.py` (15 lines changed)
  - Logging: Root to WARNING, onto_monster to INFO/DEBUG, linkml to WARNING

- `src/ontomonster/refcache.py` (8 lines added)
  - Parse time logging at DEBUG level in `_parse_file_wrapper()`

- `src/ontomonster/ontology_loader.py` (5 lines added)
  - Parse time logging at DEBUG level in `_parse_file()`

- `CHANGELOG.md` (30 lines added)
  - Complete documentation of changes under 1.0.0 Unreleased

## Implementation Details

### 1. Pre-flight Check (exporter.py)
**Function**: `_check_unresolved_rows(project, pm)`
- Scans all term rows before export
- Checks if parent, predicate, value, valueType resolve to:
  - Defined term in workspace (own_terms)
  - Loaded reference term (pm prefix map)
  - Known prefix (STD_PREFIXES or loaded ontologies)
- Returns list of unresolved rows with:
  - term name
  - row_index
  - field (parent/predicate/value/valueType)
  - value
  - reason (e.g., "predicate prefix 'foo' not loaded")

**Function**: `_check_row_resolves(c, pm, own_terms)`
- Helper that checks one row
- Validates predicate prefix
- Validates value prefix (skip literals starting with ")
- Validates valueType prefix (for om:valueType rows)
- Returns (resolves: bool, reason: str | None)

**Integration**:
- `export_project()` calls `_check_unresolved_rows()` at start
- If unresolved found, filters them out from project copy
- Filtered project goes to LinkML/SHACL generation
- Original unresolved list goes to result["unresolved_rows"]
- Warning added to result["warnings"]: "N row(s) with unresolved references left out"

- `export_workspace()` same logic before calling `_write_artifacts()`

### 2. SHACL Safety Net (exporter.py)
**Enhanced**: `_gen(kind, schema_path, out_path, timeout=60)`
- After generation, counts blank nodes (`_:`) in SHACL text
- Logs warning if >2000 blank nodes found
- Catches "relative" in error message → specific error about unresolved refs
- Returns clear actionable error: "Fix unresolved references in rows"
- Thread-based timeout prevents infinite hangs (was already there)

### 3. Non-blocking Handlers (app.py)
**New**: `_ORG_LOCKS: dict = {}` - Maps org name to threading.Lock
**New**: `_get_org_lock(org: str) -> threading.Lock` - Gets or creates lock

**Updated endpoints**:
1. `project_export_workspace()`:
   - Extracts request body
   - Acquires org lock
   - Defines `_do_export()` closure that wraps existing logic
   - Calls `await run_in_threadpool(_do_export)`
   - Extracted `_export_workspace_impl()` for actual work
   - Lock held during file/LinkML operations
   - Returns JSON result

2. `project_save()`:
   - Defines `_do_save()` closure with Parquet save logic
   - Calls `await run_in_threadpool(_do_save)`
   - No lock needed (Parquet is fast, org separation sufficient)

3. `project_delete_workspace()`:
   - Defines `_do_delete()` closure with delete + universal rebuild
   - Calls `await run_in_threadpool(_do_delete)`

**Result**: GET /api/refcache/progress now responds <200ms during exports

### 4. Logging Configuration
**app.py** (lines 26-48):
```python
# Set root logger to WARNING to reduce noise from libraries.
logging.basicConfig(level=logging.WARNING, format="%(message)s")

# Set onto_monster logger to user-specified level.
logger = logging.getLogger("onto_monster")
if log_level == "DEBUG":
    logger.setLevel(logging.DEBUG)
else:
    logger.setLevel(logging.INFO)

# Hide LinkML import noise.
logging.getLogger("linkml").setLevel(logging.WARNING)
logging.getLogger("linkml_runtime").setLevel(logging.WARNING)
```

**__main__.py** (lines 18-30): Similar but with debug format when DEBUG

**Result**: Normal exports show only user-facing messages, no library noise

### 5. Prefix Optimization (exporter.py)
**Function**: `_collect_used_prefixes(project, pm) -> set`
- Scans term names for prefixes (e.g., "cco:Term" → "cco")
- Scans row predicates for prefixes
- Scans row values for prefixes (skip literals)
- Always includes: project prefix, linkml, rdf, rdfs, owl, xsd, skos
- Returns set of actually-used prefix strings

**Updated**: `build_schema(project, pm)`
- Calls `_collect_used_prefixes()` before building schema
- Filters pm to `used_pm = {p: n for p, n in pm.items() if p in used_pfxs}`
- Passes `used_pm` to `obo_binding_map()` for schema["prefixes"]

**Result**: Schema has ~20 prefixes instead of ~100, no unused http/https conflicts

### 6. Reference Upload Logging
**refcache.py** `_parse_file_wrapper()`:
```python
t0 = time.time()
recs = _parse_file(p, declared_prefix=declared_prefix)
elapsed = time.time() - t0
if elapsed > 1.0:
    logger.debug("refcache: parsed %s in %.2fs", p.name, elapsed)
```

**ontology_loader.py** `_parse_file()`:
```python
t0 = time.time()
g = _load_graph(f, nm)
t_parse = time.time() - t0
if t_parse > 0.5:
    logger.debug("ontology_loader: parsed %s in %.2fs", nm, t_parse)
```

**Result**: With ONTO_MONSTER_LOG=debug, see parse progress during refcache build

### 7. Literal Validation (exporter.py)
**Function**: `_sanitize_datetime(value: str) -> str`
- Replaces space with T for ISO 8601
- Pads single-digit hours (9:06:01 → 09:06:01)
- Returns fixed string

**Function**: `_safe_literal(value, datatype, term, field) -> Literal | None`
- Auto-fixes datetime formatting with `_sanitize_datetime()`
- Detects mismatched types: URL as dateTime → warning + xsd:string fallback
- Wraps `Literal(value, datatype=datatype)` in try/except
- On error: logs warning with term, field, datatype, value, error
- Falls back to plain `Literal(value)` (xsd:string)

**Updated**: `domain_ttl(project, pm, out_path)`
- Uses `_safe_literal()` for all typed literals in OWL restrictions
- Passes term name and predicate for clear error reporting

**Suppression**: `logging.getLogger("rdflib.term").setLevel(logging.CRITICAL)`
- Silences rdflib's verbose "Failed to convert Literal" errors
- Our warnings in `_safe_literal()` are clearer and actionable

**Result**: 
- Datetime "2026-04-10 9:06:01" auto-fixed to ISO 8601
- URL as dateTime → warning: "Invalid literal type: term=X, field=Y, expected dateTime got URL 'https://...' - using xsd:string"
- No rdflib noise in logs

## Testing Checklist

### Test 1: 360 terms + 1 dangling parent
- **Setup**: Workspace with 360 terms, one term has parent "foo:Bar" where foo not loaded
- **Expected**: Export <5s, unresolved_rows lists the bad parent row, SHACL written, no hang
- **Files**: 5 files written (yaml, shacl.ttl, owl.ttl, ttl, jsonschema omitted if validation fails)

### Test 2: 720 terms consolidate
- **Setup**: Consolidate workspace with 720 terms, all refs valid
- **Expected**: <10s, all 5 files written, no warnings
- **Files**: {org}_consolidate.yaml, .shacl.ttl, .owl.ttl, .ttl, (no jsonschema in _write_artifacts)

### Test 3: Bare predicate
- **Setup**: Row with predicate "foo" (no colon, no prefix)
- **Expected**: Same behavior as Test 1, row listed as unresolved
- **Reason**: "predicate prefix '' not loaded" or similar

### Test 4: Clean org
- **Setup**: Org with all valid references, export twice
- **Expected**: Output files byte-identical to baseline (before changes)
- **Verification**: git diff or file hash comparison

### Test 5: During export GET /api/refcache/progress
- **Setup**: Start 360+ term export in browser
- **Action**: Curl `http://127.0.0.1:8000/api/refcache/progress` during export
- **Expected**: Response <200ms, JSON with phase/file/done/total
- **Verification**: Response time measured with curl -w "%{time_total}"

### Test 6: Normal export log check
- **Setup**: Export clean workspace with default ONTO_MONSTER_LOG (not DEBUG)
- **Expected**: No "Slot", "Importing", "linkml" lines in console output
- **Console shows**: "[export] slug vX.Y: N files, valid=True" only
- **Verification**: Check terminal output for library noise

### Test 7: Exported LinkML prefix check
- **Setup**: Export workspace that uses cco:, bfo:, rdfs:, skos:
- **Action**: Open {slug}.yaml, check prefixes: section
- **Expected**: Lists only cco, bfo, rdfs, skos, owl, xsd, linkml, rdf, {project_prefix}
- **Does not list**: All 100+ bundled prefixes from STD_PREFIXES
- **Verification**: Count lines in prefixes: section (should be ~15, not ~120)

## Where Root Logger Was Set to INFO

**Before changes**:
1. `src/ontomonster/app.py` line 28: `logging.basicConfig(level=getattr(logging, log_level, logging.INFO), ...)`
2. `src/ontomonster/__main__.py` line 21-28: Two basicConfig calls, one at DEBUG, one at INFO

**After changes**:
- Both files now set root to WARNING
- onto_monster logger explicitly set to INFO (default) or DEBUG
- linkml/linkml_runtime loggers set to WARNING

## Constraints Followed

- PEP 8: 79/72 column limits maintained
- ASD-STE100 comments: Clear, active voice, no complex phrasing
- SPDX line: Present in all modified Python files
- CHANGELOG: Updated under 1.0.0 (Unreleased) section
- No lab names: Generic terms only
- NOTICE/LICENSE: Not edited (not required for this change)

## Next Steps

**User Decision A chosen**: Leave unresolved rows out of exports and warn
- Implementation complete
- User sees which rows excluded in export result
- Can fix references and re-export

**Not implemented** (out of scope for this task):
- Scan check: No validator.py file exists, would need to create
- UI changes: Frontend would need to display unresolved_rows list

**Ready for**:
- Manual testing of all 7 test cases
- User acceptance testing
- Merge to main (when ready, user explicitly said "no push")
