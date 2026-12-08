"""Import and export API routes."""

# Standard library
import base64
import logging
import os
import tempfile
from pathlib import Path

# Third party
from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

# Local
from ontomonster.document_upload import analyze_draft as asset_analyzer
from ontomonster.document_upload import grid_read as grid_reader
from ontomonster.project import parquet as pqs
from ontomonster.api.state import _current
from ontomonster.ontology_upload.onto_parse import _parse_file
from ontomonster.project.model import slugify
from ontomonster.project.io import import_project_from_text

logger = logging.getLogger("onto_monster")

router = APIRouter()


@router.post("/api/project/import-save")
async def project_import_save(req: Request):
    """Import previous work from a save/ folder that the user selects.

    The function reads the Parquet working drafts (and the latest
    versions). It returns the terms and groups of each workspace. The
    client can then bring them into the current view. The path can be
    the save/ folder or a folder that contains it.
    """
    b = await req.json()
    raw = (b.get("save_dir") or "").strip()
    if not raw:
        return JSONResponse({"error": "No folder given."}, status_code=400)
    sd = Path(raw).expanduser()
    if not sd.is_dir():
        return JSONResponse(
            {"error": f"Not a folder: {sd}"}, status_code=400
        )
    # Accept a folder that contains save/, or the save/ folder itself.
    if (
        not (sd / "history.parquet").exists()
        and not (sd / "working.parquet").exists()
    ):
        if (sd / "save").is_dir():
            sd = sd / "save"
    out = []
    try:
        slugs = set(pqs.list_workspaces(sd)) | set(pqs.list_working(sd))
    except Exception as e:  # noqa: BLE001
        return JSONResponse(
            {"error": f"Could not read save data: {e}"}, status_code=400
        )
    for slug in sorted(slugs):
        w = None
        try:
            w = pqs.load_working(sd, slug) or pqs.load_version(sd, slug)
        except Exception:  # noqa: BLE001
            w = None
        if w and w.get("terms"):
            out.append(
                {
                    "slug": slug,
                    "terms": w["terms"],
                    "groups": w.get("groups", []),
                    "cited": w.get("cited", []),
                    "version": w.get("version"),
                }
            )
    if not out:
        return JSONResponse(
            {
                "error": f"No saved workspaces found in {sd}",
                "save_dir": str(sd),
                "workspaces": [],
            }
        )
    logger.info(
        "[import-save] %s -> %d workspace(s): %s",
        sd, len(out), [w['slug'] for w in out]
    )
    return JSONResponse(
        {"workspaces": out, "count": len(out), "save_dir": str(sd)}
    )


@router.post("/api/project/import-ttl")
async def project_import_ttl(req: Request):
    pr = _current()
    if not pr:
        return JSONResponse({"error": "No project open."}, status_code=400)
    b = await req.json()
    fn = b.get("filename", "")
    p = pr.ttl_dir / fn
    if not p.is_file():
        return JSONResponse(
            {"error": f"No such file in ttl/: {fn}"}, status_code=404
        )
    try:
        proj = import_project_from_text(
            p.read_text(encoding="utf-8", errors="replace")
        )
        proj["slug"] = slugify(Path(fn).stem)
        return JSONResponse(proj)
    except Exception as e:  # noqa: BLE001
        return JSONResponse({"error": str(e)}, status_code=500)


@router.post("/api/grid-preview")
async def grid_preview(req: Request):
    """Return the raw 2D cell grid of an uploaded CSV, TSV or XLSX file.

    The inspector shows it for hand labels. The function makes no
    guesses about semantics.
    """
    b = await req.json()
    fn = str(b.get("filename", "asset"))
    try:
        if b.get("b64"):
            raw = base64.b64decode(b["b64"])
            grid = grid_reader.read_grid(fn, raw_bytes=raw)
        else:
            grid = grid_reader.read_grid(fn, raw_text=b.get("text", "") or "")
        return JSONResponse(grid)
    except Exception as e:  # noqa: BLE001
        return JSONResponse(
            {"error": f"Could not read {fn}: {e}"}, status_code=500
        )


@router.post("/api/analyze-asset")
async def analyze_asset(req: Request):
    """Analyze a data asset and return a normalized ontology draft.

    The draft fills a workspace in advance. The asset can be CSV, a
    HuggingFace yaml and md card, XML or Parquet. The body has
    {filename, text} for text formats or {filename, b64} for binary
    formats (Parquet). The function never guesses semantics. It leaves
    predicates and subclass blank.
    """
    b = await req.json()
    fn = str(b.get("filename", "asset"))
    try:
        if b.get("b64"):
            raw = base64.b64decode(b["b64"])
        else:
            txt = b.get("text", "") or ""
            if txt[:1] == "﻿":
                txt = txt[1:]
            raw = txt.encode("utf-8")
        draft = asset_analyzer.analyze(fn, raw)
        return JSONResponse(draft)
    except Exception as e:  # noqa: BLE001
        return JSONResponse(
            {"error": f"Could not analyze {fn}: {e}"}, status_code=500
        )


@router.post("/api/import-ref")
async def import_ref(req: Request):
    """Parse an uploaded ontology into ONE cleaned reference record.

    The logic is the same as in the mid-level reference loader: only the
    primary and canonical namespaces, a correct title and description,
    and robust TTL and RDF/XML parsing.
    """
    b = await req.json()
    text = b.get("text", "")
    if text and text[:1] == "﻿":
        text = text[1:]
    fn = b.get("filename", "import.ttl")
    suf = os.path.splitext(fn)[1] or ".ttl"
    fd, tmp = tempfile.mkstemp(suffix=suf)
    os.close(fd)
    tmp = Path(tmp)
    try:
        tmp.write_text(text, encoding="utf-8")
        recs = _parse_file(tmp, name=fn)
        rec = (
            recs[0]
            if recs
            else {"file": fn, "error": "no declared terms found"}
        )
        rec.setdefault("file", fn)
        rec["source"] = "import"
        rec["cls"] = len(rec.get("classes", []))
        rec["rel"] = len(rec.get("props", []))
        return JSONResponse(rec)
    except Exception as e:  # noqa: BLE001
        return JSONResponse({"file": fn, "error": str(e)})
    finally:
        try:
            tmp.unlink()
        except OSError:
            pass


@router.post("/api/import")
async def import_ep(req: Request):
    b = await req.json()
    fn = (b.get("filename") or "").lower()
    text = b.get("text", "")
    try:
        if fn.endswith((".yaml", ".yml")):
            from ontomonster.project.linkml import schema_text_to_project

            return JSONResponse(schema_text_to_project(text))
        if fn.endswith((".owl", ".rdf")):
            return JSONResponse(import_project_from_text(text, "xml"))
        return JSONResponse(import_project_from_text(text))
    except Exception as e:  # noqa: BLE001
        return JSONResponse({"error": str(e)})
