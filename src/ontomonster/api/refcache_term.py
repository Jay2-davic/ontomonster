"""Reference cache and term lookup API routes."""

# Standard library
import logging
from pathlib import Path

# Third party
from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

# Local
from ontomonster.ontology_upload import onto_refcache as refcache
from ontomonster.api._workspace import TERM_EXTS, _ref_sources
from ontomonster.api.errors import make_error_response
from ontomonster.api.state import ROOTS, _current
from ontomonster.ontology_upload.onto_meta import _load_sources_yaml

logger = logging.getLogger("onto_monster")

router = APIRouter()


@router.get("/api/domains")
def domains_map():
    """Return the coarse subject-domain groups from the
    reference-ontologies repo.

    The groups come from the field "domain" of each ontology in
    sources.yaml. The glossary uses them. The keys are the ontology id
    and its declared prefix. The result is empty if the repo or the
    field is not there.
    """
    out = {}
    rr = ROOTS.get("reference_root", "")
    if rr:
        p = Path(rr) / "sources.yaml"
        if p.is_file():
            try:
                import yaml as _yaml

                data = _yaml.safe_load(p.read_text(encoding="utf-8")) or {}
                for o in data.get("ontologies") or []:
                    d = o.get("domain")
                    if not d:
                        continue
                    if o.get("id"):
                        out[o["id"]] = d
                    if o.get("prefix"):
                        out[o["prefix"]] = d
            except Exception as e:  # noqa: BLE001
                logger.debug("domains: could not read sources.yaml: %s", e)
    return JSONResponse({"domains": out})


@router.post("/api/refcache/build")
def refcache_build():
    pr = _current()
    if not pr:
        return {
            "started": False,
            "total": 0,
        }  # No project is open yet. Do nothing. This is not an error.
    sources = _ref_sources(pr)
    # Built-in plus external sources.yaml, for declared prefixes
    sources_yaml_data = _load_sources_yaml()
    refcache.build_async(pr.refcache_dir, sources, sources_yaml_data)
    return {"started": True, "total": len(sources)}


@router.post("/api/refcache/sync-sources")
def refcache_sync_sources():
    """Sync sources.yaml with ontology files in the reference folders."""
    rr = ROOTS.get("reference_root", "")
    if not rr:
        return make_error_response("No reference root", status_code=400)
    report = refcache.sync_sources_yaml(Path(rr))
    return JSONResponse(report)


@router.post("/api/refcache/clear")
def refcache_clear():
    pr = _current()
    if pr is None:
        return JSONResponse({"error": "no project open"}, status_code=400)
    from ontomonster.ontology_upload import onto_parse as ontology_loader

    refcache.clear(pr.refcache_dir)
    ontology_loader.clear_cache()
    return {"ok": True}


@router.post("/api/project/add-references")
async def project_add_references(req: Request):
    """Save uploaded reference files in the ontologies/ folder of the
    project.

    They then load automatically at each open, with no new upload. The
    caller then starts a refcache build to parse and index them.
    """
    pr = _current()
    if pr is None:
        return JSONResponse({"error": "no project open"}, status_code=400)
    b = await req.json()
    odir = pr.ontologies_dir
    odir.mkdir(parents=True, exist_ok=True)
    written, failed = [], []
    for it in b.get("files", []):
        fn = Path(str(it.get("filename", ""))).name  # Remove any path.
        if not fn or Path(fn).suffix.lower() not in TERM_EXTS:
            failed.append(fn or "(unnamed)")
            continue
        try:
            _txt = it.get("text", "")
            if _txt and _txt[:1] == "﻿":
                _txt = _txt[1:]
            (odir / fn).write_text(_txt, encoding="utf-8")
            written.append(fn)
        except Exception as e:  # noqa: BLE001
            failed.append(fn + ": " + str(e))
    return {"ok": True, "written": written, "failed": failed}


@router.get("/api/refcache/progress")
def refcache_progress():
    return refcache.progress()


@router.get("/api/refsearch")
def refsearch(
    prefix: str = "", q: str = "", kind: str = "class", limit: int = 50
):
    pr = _current()
    if not pr:
        return JSONResponse({"results": []})
    try:
        limit = max(1, min(int(limit), 200))
    except (TypeError, ValueError):
        limit = 50
    results = refcache.search(pr.refcache_dir, prefix, q, kind, limit)
    return {"prefix": prefix, "q": q, "results": results}


@router.get("/api/glossary")
def glossary(
    prefix: str = "",
    q: str = "",
    kind: str = "all",
    offset: int = 0,
    limit: int = 200,
    letter: str = "",
):
    pr = _current()
    if not pr or not prefix:
        return JSONResponse(
            {"prefix": prefix, "total": 0, "rows": [], "letters": []}
        )
    try:
        limit = max(1, min(int(limit), 50000))
        offset = max(0, int(offset))
    except (TypeError, ValueError):
        limit, offset = 200, 0
    return JSONResponse(
        refcache.glossary(
            pr.refcache_dir, prefix, q, kind, offset, limit, letter
        )
    )


@router.get("/api/ontologies")
def ontologies():
    """Return the bundled ontology list. The app ships none, so this is
    always empty."""
    return JSONResponse([])
