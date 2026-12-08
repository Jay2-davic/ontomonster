# Pyoxigraph Parser Prototype

This folder is a validation prototype. It does not touch the production app.
The app still uses rdflib. Nothing in `src/` changes because of this folder.

## Files

- `ontology_loader_oxigraph.py`: A pyoxigraph version of the reference
  `_parse_file` function. It reads a file with pyoxigraph only.
- `test_compare.py`: Runs the rdflib reference and the pyoxigraph version
  on each test file. It prints the counts, the parse times and the
  differences.
- `README.md`: This file.

## Prerequisites

Install the libraries:

    pip install pyoxigraph rdflib

## How to run

Run the script from the repository root:

    python .test\test_compare.py

The script always exits with code 0. The report ends with PASS or
DIFFERENCES for each file.

## Optional file

The test uses `aism.owl`, but this file is optional. If it is not in
`src\ontomonster\data\ontologies\`, the script prints
"skipped: file not found".

## Usage

Set environment variable before starting OntoMonster:

**Windows:**
```cmd
set ONTO_USE_PYOXIGRAPH=1
ontomonster
```

**Linux/Mac:**
```bash
export ONTO_USE_PYOXIGRAPH=1
ontomonster
```

Look for log message: "Using pyoxigraph parser (16x faster)"

**To disable (use rdflib):**
```cmd
set ONTO_USE_PYOXIGRAPH=0
ontomonster
```
