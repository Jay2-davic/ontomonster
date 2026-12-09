# Changelog

All notable changes to OntoMonster are in this file. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/). The project uses
[Semantic Versioning](https://semver.org/).

## [1.1.0] - 2026-12-09

Major architecture refactor: improved code organization, bug fixes, and
performance enhancements.

### Added

- 20-module architecture with focused responsibilities:
  - `ontology_upload/` (parsing, metadata, reference cache)
  - `document_upload/` (file reading, draft analysis)
  - `project/` (model, I/O, parquet storage, workspaces, LinkML)
  - `export/` (consolidation, unit export, assembly)
  - `api/` (route modules with clean boundaries)
  - `util/` (prefixes, text processing)
- Pyoxigraph parser as default (16x faster than rdflib) with automatic
  fallback.
- Proper test structure mirroring `src/` for unit and integration tests.
- Development tools in `dev/` (`benchmark_parsers`, `verify_pyoxigraph`).
- Automatic OWL type inference for properties and classes in exports:
  - Properties with `rdfs:range` pointing to XSD datatypes automatically typed as `owl:DatatypeProperty`
  - Properties with `rdfs:range` pointing to classes automatically typed as `owl:ObjectProperty`
  - Standard annotation properties (rdfs:label, skos:prefLabel, etc.) automatically typed as `owl:AnnotationProperty`
  - Terms with `rdf:type` pointing to user-defined classes automatically typed as `owl:NamedIndividual`
  - Complete type precedence: explicit rdf:type > annotation > object property > datatype property > individual > class

### Changed

- `app.py` reduced from 2181 to 159 lines (93% reduction).
- 42 routes organized into 4 router modules (`export`, `import_export`,
  `project_workspace`, `refcache_term`).
- PEP 8 compliant import order throughout the codebase.
- Removed bundled ontologies. All references are external.

### Removed

- Roughly 2000 lines of duplicate code that shadowed the organized modules.

### Fixed

- **Critical:** Unified state objects. Routes and helpers now read and write
  the same `STATE` and `ROOTS`. Separate objects caused data loss.
- Domain and range filter runs only when the target node exists. This fixes
  autocomplete that showed only "influenced" for PROV-O.
- ICE classes with both `rdfs:subClassOf` and `rdfs:range` now correctly export as `owl:Class` instead of properties
- Internal `om:` namespace no longer appears in exported file declarations

## [1.0.0] - 2026-11-30

First public release. OntoMonster is a local tool that helps you build
ontologies that align with BFO and CCO. It has autofill from reference
ontologies, a consistency scan, and validated export.

### Added

- Org and workspace structure: `<org>_workspace/`, `<org>_consolidate/` and
  `<org>/save/`. Move workspace, Import previous work, and Load or Start new.
- Term inspector with category, label, definition and relationships.
- Autofill from all loaded reference ontologies by label, code and alt label.
- Import of data files: CSV, TSV, Excel, XML, JSON, Parquet and data cards.
  Mark headers, values and blocks, then review the draft.
- Import of OWL and RDF ontologies as editable workspace terms.
- Native OWL/XML reader with streaming parse.
- `owl:ObjectProperty` terms with `rdfs:subPropertyOf`, `rdfs:domain` and
  `rdfs:range`. They export as direct triples.
- List checkbox (`om:isList`) on a field. It maps to LinkML `multivalued`.
- Extra xsd to LinkML datatype mappings for integer and float types.
- Scan for orphans, empty fields, broken or invented references, datatype
  mismatches, duplicates, conflicts and missing OWL types.
- Export to OWL (`.ttl`, `.rdf`, `.jsonld`), LinkML (`.yaml`) and SHACL
  (`.shacl.ttl`). LinkML validates the result.
- Pre-flight reference check. Export leaves out rows with unresolved
  references and reports each row.
- Namespace combination rules in `value_scopes.yaml`. A crosswalk builder
  links same-label terms (first rule: UO and QUDT units).
- Prefix alignment. Reference ontologies use the prefix from `sources.yaml`.
  IRI fallback resolves terms when a prefix is not loaded.
- Glossary of loaded ontologies, grouped by subject domain.
- Relationship map with Single and Full tabs, Hierarchy and Star layouts,
  a SPACING slider and a Maximize button.
- Light and dark themes.
- CORS middleware with secure localhost defaults. Set
  `ONTO_MONSTER_CORS_ORIGINS` for production.
- `GET /health` and `GET /ready`. `/ready` returns HTTP 503 until a project
  is open.
- Structured error responses with `error`, `detail` and `code`.
- `.env.example` with all configuration options.
- `ontomonster` command and `python -m ontomonster`. Install with pip or
  Pixi. The command closes a busy port and opens the browser.
- Parallel parsing of reference files (up to 6 workers) and faster warm
  starts.
- Community files: Code of Conduct, Contributing guide, license and notice,
  and release checklist.
- User guide with screenshots, and a script to make them
  (`dev/capture_docs.py`).

### Changed

- Python 3.10 or later is required. Python 3.10 uses `tomli`.
- Datatype dropdown is simpler.
- Graph tabs are now Single and Full (earlier Focus and Bloom).
- Only `owl:ObjectProperty` is a property type. Ranges can still be xsd
  datatypes.
- Print statements are now structured log messages. Default level is INFO.
  Set `ONTO_MONSTER_LOG=debug` for more detail.
- Exception handlers catch specific types where safe.
- Exports, saves, moves, renames and deletes run in the thread pool. One lock
  for each org stops overlapping exports.
- Progress polling starts at 500 ms and slows to 1000 ms.
- LinkML schemas have only the prefixes that the ontology uses.
- Value autofill shows each IRI once and groups same-label terms.
- Docs merged: Usage is the Quick reference in `docs/GUIDE.md`. Architecture
  and Data model are in `docs/MAINTAINING.md`.
- Code follows PEP 8. Docs follow ASD-STE-100.

### Fixed

- `__version__` now matches the release version.
- Import Ontology adds editable workspace terms. It no longer adds to the
  reference cache.
- Reference cache build no longer skips large files. The timeout for each
  file is 60 seconds and there is no global timeout.
- Slow SHACL generation from relative IRIs. LinkML runs with a 60 second
  timeout and the export reports the first offending IRIs.
- Server responds during exports (progress in under 200 ms).
- Duplicate entries in value autofill.
- Datetime format problems are fixed or fall back to `xsd:string` with a
  warning.
- 405 error on `/api/project/status`. The route now accepts GET.
- Double OBO namespace (`BFO_BFO_`). The app reads namespaces from files.
- Scan no longer flags `om:` structural predicates, or invented relations
  when no properties are loaded.
- Windows encoding error and relative import paths.

### Removed

- `owl:DatatypeProperty` support. Change it to `owl:ObjectProperty`.
- `run.sh`, `.python-version`, `CHANGES.md` and `CLAUDE.md`.
- `/api/refcache/progress` entries in the access log.

[1.0.0]: https://github.com/Jay2-davic/ontomonster/releases/tag/v1.0.0
