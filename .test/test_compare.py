"""Compare the rdflib and pyoxigraph ontology parsers.

Run from the repository root:

    python .test\\test_compare.py

The script runs the reference _parse_file (rdflib) and the pyoxigraph
prototype on each test file, then prints the differences. It always
exits with code 0. The report states PASS or DIFFERENCES.
"""

import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SRC = REPO / "src"
TEST_DIR = REPO / ".test"
sys.path.insert(0, str(SRC))
sys.path.insert(0, str(TEST_DIR))

from ontology_loader_oxigraph import parse_file_oxigraph  # noqa: E402
from ontomonster.ontology_upload.onto_parse import (  # noqa: E402
    _parse_file,
)

TEST_FILES = [
    REPO / "src" / "ontomonster" / "data" / "ontologies" / "prov-o.ttl",
    REPO / "src" / "ontomonster" / "data" / "ontologies" / "aism.owl",
]


def _split_reference(recs: list) -> dict:
    """Flatten the reference output into one common shape.

    The reference keeps classes and properties in separate lists,
    named "classes" and "props". Its "classes" list also holds the
    named individuals and the domain individuals. It has no separate
    kind marker for them, so they are counted as classes here.
    """
    out = {
        "classes": [],
        "properties": [],
        "namespaces": {},
        "title": None,
        "description": None,
    }
    for rec in recs:
        if "error" in rec:
            raise RuntimeError(rec["error"])
        out["classes"].extend(rec.get("classes", []))
        out["properties"].extend(rec.get("props", []))
        out["namespaces"].update(rec.get("namespaces", {}))
        if out["title"] is None:
            out["title"] = rec.get("title")
        if out["description"] is None:
            out["description"] = rec.get("desc")
    return out


def run_reference(path: Path) -> tuple[dict, float]:
    """Run _parse_file on a file and return (result, seconds)."""
    t0 = time.perf_counter()
    recs = _parse_file(path)
    elapsed = time.perf_counter() - t0
    return _split_reference(recs), elapsed


def run_oxigraph(path: Path) -> tuple[dict, float, float]:
    """Run parse_file_oxigraph and return (result, total, load seconds).

    The total time covers the whole call, so it includes the prefix
    pass. The load time is the store load alone, as the module
    reports it in parse_seconds. Both numbers are printed.
    """
    t0 = time.perf_counter()
    res = parse_file_oxigraph(path)
    elapsed = time.perf_counter() - t0
    return res, elapsed, res["parse_seconds"]


def codes(records: list) -> set:
    """Return the set of pfx:c codes for a list of records."""
    return {f"{r['pfx']}:{r['c']}" for r in records}


def compare_file(path: Path) -> bool:
    """Compare both parsers on one file. Return True when they agree."""
    print("=" * 66)
    print(f"File: {path.name}")
    print("=" * 66)
    if not path.exists():
        print(f"skipped: file not found ({path})")
        print()
        return True

    ref, t_ref = run_reference(path)
    oxi, t_oxi_total, t_oxi_load = run_oxigraph(path)

    print("--- rdflib (reference) ---")
    print(f"Parse time: {t_ref:.3f}s")
    print(f"Classes: {len(ref['classes'])}")
    print(f"Properties: {len(ref['properties'])}")
    print(f"Namespaces: {len(ref['namespaces'])}")
    print(f"Title: {ref['title']}")
    print(f"Description: {ref['description']}")
    print()
    print("--- pyoxigraph (prototype) ---")
    print(f"Parse time (store load): {t_oxi_load:.3f}s")
    print(f"Total call time (incl. prefix pass): {t_oxi_total:.3f}s")
    print(f"Classes: {len(oxi['classes'])}")
    print(f"Properties: {len(oxi['properties'])}")
    print(f"Namespaces: {len(oxi['namespaces'])}")
    print(f"Title: {oxi['title']}")
    print(f"Description: {oxi['description']}")
    print()

    ok = True
    print("--- diff ---")
    if len(ref["classes"]) != len(oxi["classes"]):
        ok = False
    if len(ref["properties"]) != len(oxi["properties"]):
        ok = False
    if ref["title"] != oxi["title"]:
        ok = False
        print(f"Title differs: rdflib={ref['title']!r} "
              f"oxigraph={oxi['title']!r}")
    if ref["description"] != oxi["description"]:
        ok = False
        print("Description differs.")

    ref_ns = set(ref["namespaces"].items())
    oxi_ns = set(oxi["namespaces"].items())
    only_ref_ns = sorted(ref_ns - oxi_ns)
    only_oxi_ns = sorted(oxi_ns - ref_ns)
    if only_ref_ns or only_oxi_ns:
        ok = False
    print(f"Namespaces only in rdflib ({len(only_ref_ns)}):")
    for pfx, ns in only_ref_ns:
        print(f"  {pfx} -> {ns}")
    print(f"Namespaces only in oxigraph ({len(only_oxi_ns)}):")
    for pfx, ns in only_oxi_ns:
        print(f"  {pfx} -> {ns}")

    for label, key in (("classes", "classes"), ("properties", "properties")):
        ref_codes = codes(ref[key])
        oxi_codes = codes(oxi[key])
        only_ref = sorted(ref_codes - oxi_codes)
        only_oxi = sorted(oxi_codes - ref_codes)
        if only_ref or only_oxi:
            ok = False
        print(f"{label} only in rdflib ({len(only_ref)}):")
        for code in only_ref:
            print(f"  {code}")
        print(f"{label} only in oxigraph ({len(only_oxi)}):")
        for code in only_oxi:
            print(f"  {code}")

    speedup = t_ref / t_oxi_load if t_oxi_load > 0 else float("inf")
    print()
    print(f"Speedup (rdflib / oxigraph store load): {speedup:.1f}x")
    print(f"Result for {path.name}: {'PASS' if ok else 'DIFFERENCES'}")
    print()
    return ok


def main() -> None:
    """Run the comparison on each test file and print the summary."""
    results = {}
    for path in TEST_FILES:
        results[path.name] = compare_file(path)
    print("=" * 66)
    print("Summary")
    for name, ok in results.items():
        print(f"  {name}: {'PASS' if ok else 'DIFFERENCES'}")
    print("=" * 66)


if __name__ == "__main__":
    main()
