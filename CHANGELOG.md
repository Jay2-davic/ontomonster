# Changelog

This file lists all notable changes to OntoMonster. The project uses
[Semantic Versioning](https://semver.org/).

## [1.0.0] - Not yet formally released

OntoMonster is a local tool that helps you build 
ontologies that align with BFO and CCO. It has autofill from reference 
ontologies, a consistency scan, and validated export. Everything runs on 
your computer.

### Recent Additions (pre-release)

**Production Readiness Improvements**
- CORS middleware added with secure defaults for localhost. Configure
  production origins via ONTO_MONSTER_CORS_ORIGINS environment variable.
- Health check endpoints: GET /health returns server status, GET /ready
  checks if refcache is loaded and server is ready to serve requests.
- Structured error responses: All API endpoints return consistent error
  format with error message, optional detail, and machine-readable code.
- Logging improvements: Replaced user-facing print() statements with
  structured logging. Output maintained for users at INFO level.
- Exception handling refinement: Narrowed exception handlers to specific
  types (ValueError, KeyError, FileNotFoundError, OSError) where safe.
  Broad handlers kept only where truly needed with explanatory comments.
- Configuration documentation: Added .env.example file and CLAUDE.md
  with production deployment guidance including CORS configuration.

**Import Routing Fix**
- "Import Ontology" button now imports ontology files into the workspace
  as editable terms instead of adding them to the reference cache. The
  button creates new workspaces with the imported classes. Reference
  ontologies should be managed separately in the reference-ontologies
  repository.

**Reference Cache Build Performance Fix**
- Fixed regression where 5-second per-file timeout and 120-second global
  timeout caused ALL reference ontologies (chebi.owl, dron.owl, mondo.owl,
  etc.) to timeout and be skipped during refcache build.
- Per-file timeout increased from 5s to 60s to allow large OWL files
  (50+ MB) sufficient time to parse. Large reference ontologies typically
  parse in 20-30 seconds.
- Global timeout removed - all files now get a chance to parse. Only
  genuinely hung files (>60s) are skipped.
- Progress logging every 10 seconds shows parsing activity.
- Files that timeout or error are logged and skipped instead of blocking
  the entire build.

**SHACL Performance and Server Responsiveness Fixes**
- Pre-flight reference check: Before LinkML/SHACL generation, detects rows
  with unresolved parent, predicate, or value references (prefixes not
  loaded). Leaves these rows out of export and reports them in the export
  result with term name, row index, field, and reason. The export never
  silently drops data - the UI shows which rows were excluded.
- SHACL safety net: If relative IRIs still reach SHACL generation and
  cause slow canonicalization (>60s timeout), the export reports the
  first 10 offending IRIs. LinkML runs with a 60s timeout to prevent
  infinite hangs.
- Non-blocking exports: Export-workspace, delete-workspace, save, move,
  and rename endpoints now run file/LinkML operations in FastAPI's
  thread pool instead of blocking the event loop. One lock per org
  prevents overlapping exports from corrupting state. GET
  /api/refcache/progress now responds in <200ms during exports.
- Logging configuration: Root logger set to WARNING. onto_monster logger
  set to INFO by default, DEBUG with ONTO_MONSTER_LOG=debug. linkml and
  linkml_runtime loggers set to WARNING to hide "Importing..." and
  "Slot..." INFO messages. Normal exports no longer print library noise.
- Prefix optimization: LinkML schema now exports only used prefixes plus
  core LinkML/OWL/SKOS prefixes, instead of all bundled prefixes. This
  reduces schema size and eliminates schema-namespace conflict warnings
  for unused prefixes.
- Reference upload logging: Parse time of each reference ontology logged
  at DEBUG level. Parallel parse progress visible during refcache build.
- Literal validation: Auto-fixes common datetime format issues (space
  instead of T). Detects mismatched datatypes (URL as dateTime) and
  falls back to xsd:string with clear warning. Suppresses rdflib's
  verbose "Failed to convert Literal" errors in favor of actionable
  warnings with term and field information.



**Namespace Combination with Generic Rule System**
- Configurable namespace combination through value_scopes.yaml. Combines
  terms from multiple ontologies that represent the same concept.
- Generic rule system: any namespace pair can be combined by normalized
  label matching (case, spaces, punctuation ignored).
- Crosswalk builder: links terms at cache build time, stores group IDs
  and member information in merged catalog.
- Primary/alternate namespace selection: each rule specifies primary 
  namespace (shown in label) and alternate namespace (shown in chip).
  Example: QUDT unit (primary) and UO (alternate) for units of measurement.
- Ambiguity handling: automatically skips labels that match multiple
  terms in one namespace (configurable per rule).
- Manual override file (crosswalk.yaml): force specific pairs to link
  or prevent automatic linking.
- Picker integration: combined terms show as single row labeled from
  primary namespace, with "also ns:code" chip for alternate namespaces.
- Click chip to expand alternates and select specific namespace.
- Stored values: real IRI of chosen member (never rewritten).
- Optional exactMatch export: switch on row to write skos:exactMatch
  triple from chosen term to twin (planned).
- Report on build: linked, skipped, unmatched counts for each namespace
  pair logged at INFO level.
- First combination rule: UO + QUDT units, unit (primary) and uo 
  (alternate), QUDT more widely accepted as gold standard.

**Prefix Alignment for Reference Ontologies**
- Reference ontologies now use declared prefix from sources.yaml as
  ontology key, not file name. QUDT files become qudt, unit,
  quantitykind (as declared) instead of qudt-schema, qudt-units,
  qudt-quantitykind (from file names).
- IRI fallback resolution: Terms resolve by IRI when prefix not loaded.
  Saved qudt-schema:hasUnit now finds definition from qudt:hasUnit.
- Prefix unification function (unifyPrefixesToDeclared) rewrites old
  prefix labels to declared prefix when IRI identical. Dry run mode
  shows changes before apply.
- Collision handling: When two files declare same prefix, first wins,
  second falls back to file name.

**OWL/XML Support**
- Native OWL/XML reader. Ontologies in OWL/XML format (like cto.owl)
  now load correctly. The reader uses streaming parse for memory
  efficiency and handles prefix declarations, class/property
  declarations, subclass axioms, annotations, domains, ranges, and
  property hierarchies. Complex class expressions (restrictions) are
  ignored and counted at DEBUG level.

**Performance Optimizations**
- Reduced startup noise. Diagnostic messages moved to DEBUG level.
  Set ONTO_MONSTER_LOG=debug to see them. Default console shows only
  the startup URL and errors.
- Faster warm starts. Catalog build skips entirely when all files are
  unchanged and sidecars exist. No loading overlay in this case.
- Parallel parsing. New or changed reference files parse in parallel
  (up to 6 workers). Largest files start first.
- Progressive polling. UI polls at 500ms, increases to 1000ms after
  5 seconds.

**Value Autocomplete Deduplication**
- Fixed duplicate entries in value autofill. Duplicates occurred when
  the same IRI was declared in multiple ontologies (e.g., UO_0000021
  in both uo.owl and chmo.owl) and when different IRIs represented the
  same concept (e.g., gram in UO, QUDT, and OM).
- IRI-based deduplication: Each IRI appears once. Winner selected by:
  ontology prefix matching IRI token, then copy with definition, then
  alphabetically first.
- Label-based grouping: Same-meaning terms grouped with "+N namespaces"
  chip. Click to expand alternates and select specific namespace.
- Winner for label group: alphabetically first (preferred list support
  planned for value_scopes.yaml).

**Bug Fixes**
- Fixed 405 error on /api/project/status. Route now accepts GET with
  query parameters (?light=1) instead of POST with body.
- Removed /api/refcache/progress from uvicorn access log to reduce
  noise.

### Projects and structure

- The system has three parts: the app (`onto-monster`), the input repo
  `reference-ontologies` (the ontologies that you standardize with) and the
  output repo `internal-ontology` (the ontologies that you build).
- At start, select **Load existing** (give the two locations) or **Start a new
  project** (create the folder structure). A progress overlay shows while the
  app restores your work and builds the reference cache.
- The app organizes the output by org and then by workspace. When you select an
  org, the app loads only the workspaces of that org. Orgs never mix. The app
  finds workspaces in nested folders, in the flat `<org>_workspace/` folder
  and in drafts that have no exported file.
- A workspace is a set of flat files in `<org>_workspace/`. An export writes
  `<workspace>.ttl`, `.rdf`, `.jsonld`, `.yaml` and `.shacl.ttl` there. A new
  export overwrites the same files.
- Each org has one save folder: `<org>/save/`. At load, the app collects the
  drafts from every earlier save location. **Import previous work** loads a
  save folder from another place.
- **Move workspace** moves a workspace to another org. It works for a
  workspace with a folder, with files, or with only a draft.
- Each org has a `<org>_consolidate/` bundle. It replaces the earlier
  `universal/` folder.

### Authoring

- The term inspector has the category (subclass of, or type), the label, the
  definition and the relationships.
- Autofill matches values against all loaded reference ontologies by label,
  code and alt label. When you select a class, the app adds its prefix.
- At load, the app removes the own-namespace prefix from your terms. It does
  not change references. The namespace stays blank until you set it.

### References and namespaces

- The app reads the namespaces of the references from the loaded files. It
  does not guess them. This removes the double OBO namespace (`BFO_BFO_`) at
  its source.
- Scan does not flag the structural predicates of onto-monster (`om:valueType`,
  `om:valueSet`, `om:valueSetRef`, `om:closedEnum` and `om:enumValue`).
- Scan does not flag a relation as invented when the ontology has no
  properties loaded.
- The Glossary shows the loaded ontologies, grouped by the subject domain in
  `reference-ontologies/sources.yaml`. Each group can collapse and has a color.
  The columns have a fixed width. A long alt label ends with an ellipsis. The
  URIs show in full.

### Quality and export

- **Scan** finds orphan and placeholder terms, empty fields, broken or
  invented references, datatype mismatches, duplicates, conflicts between
  class and individual, and missing OWL types.
- **Export** writes five files: OWL (`.ttl`, `.rdf` and `.jsonld`), LinkML
  (`.yaml`) and SHACL (`.shacl.ttl`). If a reference does not resolve, the
  export stops and shows a list of problems. The export conforms to
  ISO/IEC 21838-1, and LinkML validates it.

### Map and UI

- The map has the views Focus and Bloom, and the layouts Hierarchy and Star.
  It has controls for size, spacing and edges, and a Maximize button.
- The UI has light and dark themes. The menu has these groups: New, Edit,
  Import, Export, Delete, Revert and Exit.

### Installation and distribution

- **Simple command**: Just type `ontomonster` to run
- **Two installation methods**:
  * `pip install -e .` for editable install
  * `pixi install` for reproducible environments
- **Cross-platform support**: Windows, Linux, macOS
  * Auto-detects Python in PATH
  * Platform-specific launchers (run.sh, run.bat) for development
- **Auto port cleanup**: Automatically closes port 8000 if already in use
- **Browser auto-open**: Opens browser in 0.5 seconds
- **Entry point configured**: `[project.scripts]` in pyproject.toml

### Community health files

- `CODE_OF_CONDUCT.md` - Contributor Covenant 2.0
- `CONTRIBUTING.md` - Comprehensive contribution guidelines
- `LICENSE` and `NOTICE` - BSD-3-Clause with LLNL disclaimer
- `.github/RELEASE_CHECKLIST.md` - Release procedures and best practices
- LLNL Release Number: LLNL-CODE-2026540
- All source files have `SPDX-License-Identifier: BSD-3-Clause`

### Documentation

- **Professional README**: With logo, installation options, features
- **User Guide** (`docs/GUIDE.md`): ASD-STE-100 compliant with 32 screenshots
  * Reorganized workflow: Menu first, export last
  * Complete data import section with visual workflow
  * All 16 upload screenshots showing real usage
- **Developer docs** (`docs/MAINTAINING.md`): Screenshot procedures, standards
- **Architecture** (`docs/architecture.md`): Design philosophy and capabilities
- **Usage guide** (`docs/usage.md`): Quick reference
- **Template structure** (`template-structure/`): Example folder organization
- Automated screenshot generation: `dev/capture_docs.py`
- The guide shows how to bring in data from files (CSV, Excel, XML, JSON, Parquet, data cards)

### Code quality

- Python code conforms to PEP 8 (79 columns for code, 72 for comments)
- Documentation follows ASD-STE-100 simplified technical English
- Fixed Windows encoding issue (replaced → with ->)
- Fixed import paths (relative imports)
- Fixed state file naming consistency
- Browser opens faster (0.5s instead of 1.3s)
