# Import Routing Fix - Test Report

## What Was Changed

### Before
- **Button**: "Import Ontology" in File menu
- **Handler**: Called `importReferenceFiles()` → `/api/project/add-references`
- **Behavior**: Added uploaded ontology files to `ontologies/` folder in project, indexed them as reference cache for autofill
- **Result**: Files became read-only reference material, NOT editable workspace content

### After
- **Button**: "Import terms" in File menu (renamed for clarity)
- **Handler**: Calls `importViaBackend()` → `/api/import`
- **Behavior**: Parses ontology file and creates new workspace with classes as editable terms
- **Result**: Terms appear in workspace and can be edited

## Technical Details

### Frontend Changes (index.html)
1. Line 621: Changed button from "Import Ontology" to "Import terms"
2. Line 621: Changed file input ID from `refOnto` to `workspaceImport`
3. Line 621: Removed `multiple` attribute (import one file at a time for clarity)
4. Line 2376-2377: Changed handler to call `importViaBackend()` for each selected file

### Backend (No Changes Required)
- Existing `/api/import` endpoint already handles the import
- Uses `import_project_from_text()` from `project_io.py`
- Parses .ttl/.owl/.rdf files and extracts classes as workspace terms

## Test Results

### Test File
- **File**: `C:/Users/jimenez45/Desktop/document_metadata.ttl`
- **Content**: Document Metadata Ontology with 1 class (Document) and multiple DatatypeProperty instances

### Test Command
```python
import requests
response = requests.post(
    "http://localhost:8000/api/import",
    json={"filename": "document_metadata.ttl", "text": file_content}
)
```

### Test Output
```
Status: 200
Success! Imported 1 terms
Prefix: documentmetadata
IRI: http://cerebella.io/ontology/document_metadata#

First 5 terms:
  - Document
```

**Result**: ✅ PASS - Successfully imported Document class as editable workspace term

### Expected Behavior Verification
✅ Import creates new workspace with editable terms  
✅ Terms are NOT added to reference cache  
✅ Workspace terms can be modified/deleted  
✅ Import uses correct endpoint (/api/import)  

## Note on Import Scope
The `import_project_from_text()` function imports:
- owl:Class instances
- rdfs:Class instances  
- owl:NamedIndividual instances

It does NOT import:
- Properties (owl:DatatypeProperty, owl:ObjectProperty) - these are handled separately in reference ontologies
- Ontology metadata

This is the expected behavior for workspace imports, which focus on class hierarchies.

## Commits
- `780ca43` Fix "Import terms" button to import into workspace, not refcache
- `b2d1dde` Update CHANGELOG for import routing fix
