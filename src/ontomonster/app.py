# SPDX-License-Identifier: BSD-3-Clause
"""Local web app of OntoMonster.

The app works in a folder: the Internal Ontology Location. This folder
holds the saves of the user and the exported ontologies. The app loads
reference ontologies from the Reference Ontology Location. The user
edits terms. The app saves working drafts to Parquet files and writes
validated exports in five formats to the org folders.

To run the app, use the ontomonster command or python -m ontomonster.
Open the URL that the command prints.

Everything is local. The app uses no cloud service. The references come
from disk.
"""

import logging
import os
from pathlib import Path
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

# Configure logging based on ONTO_MONSTER_LOG environment variable.
log_level = os.environ.get("ONTO_MONSTER_LOG", "INFO").upper()
# Set root logger to WARNING to reduce noise from libraries.
logging.basicConfig(
    level=logging.WARNING,
    format="%(message)s"
)
# Set onto_monster logger to user-specified level.
logger = logging.getLogger("onto_monster")
if log_level == "DEBUG":
    logger.setLevel(logging.DEBUG)
else:
    logger.setLevel(logging.INFO)

# Hide LinkML import noise.
logging.getLogger("linkml").setLevel(logging.WARNING)
logging.getLogger("linkml_runtime").setLevel(logging.WARNING)

# Suppress rdflib "does not look like a valid URI" warnings.
# The XML parser of rdflib logs these for XML declarations and
# namespace declarations. The ontologies still load correctly.
logging.getLogger("rdflib.term").setLevel(logging.ERROR)

# Hide refcache/progress from uvicorn access log.
logging.getLogger("uvicorn.access").addFilter(
    lambda record: "/api/refcache/progress" not in record.getMessage()
)

# Mount API routers. Each router owns one group of endpoints.
from ontomonster.api import (  # noqa: E402
    export,
    import_export,
    project_workspace,
    refcache_term,
)
from ontomonster.api.state import (  # noqa: E402
    STATE,
    ROOTS,
    _persist_state,
)

BASE = Path(__file__).resolve().parent
STATIC = BASE / "static"


app = FastAPI(title="OntoMonster")

# CORS configuration. The default allows localhost origins for local
# development. Set ONTO_MONSTER_CORS_ORIGINS environment variable to
# a comma-separated list for production deployment.
cors_origins = os.environ.get(
    "ONTO_MONSTER_CORS_ORIGINS",
    "http://localhost:8000,http://127.0.0.1:8000"
).split(",")
cors_origins = [origin.strip() for origin in cors_origins if
                origin.strip()]

app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Routers keep the route logic. This file only wires them to the app.
app.include_router(export.router)
app.include_router(import_export.router)
app.include_router(project_workspace.router)
app.include_router(refcache_term.router)


@app.get("/", response_class=HTMLResponse)
def index() -> HTMLResponse:
    """Serve index.html with aggressive no-cache headers to prevent
    browser caching."""
    content = (STATIC / "index.html").read_text(encoding="utf-8")
    return HTMLResponse(
        content=content,
        headers={
            "Cache-Control": "no-cache, no-store, must-revalidate, max-age=0",
            "Pragma": "no-cache",
            "Expires": "0",
        }
    )


@app.get("/api/config/roots")
def config_roots_get():
    """Return the configured roots and whether each path exists now."""
    ref = ROOTS.get("reference_root", "")
    intl = ROOTS.get("internal_root", "")
    return JSONResponse(
        {
            "reference_root": ref,
            "internal_root": intl,
            "reference_exists": bool(ref) and Path(ref).is_dir(),
            "internal_exists": bool(intl) and Path(intl).is_dir(),
        }
    )


@app.post("/api/config/roots")
async def config_roots_set(req: Request):
    """Set one or both roots and save them.

    Check that each given path exists. Pass only the key that you want
    to change. An empty string clears a root.
    """
    b = await req.json()
    errs = []
    for key in ("reference_root", "internal_root"):
        if key in b:
            val = (b.get(key) or "").strip()
            if val and not Path(val).is_dir():
                errs.append(f"{key}: not a folder — {val}")
            else:
                ROOTS[key] = val
    _persist_state(STATE.get("project"))
    resp = {
        "reference_root": ROOTS.get("reference_root", ""),
        "internal_root": ROOTS.get("internal_root", ""),
        "reference_exists": bool(ROOTS.get("reference_root"))
        and Path(ROOTS["reference_root"]).is_dir(),
        "internal_exists": bool(ROOTS.get("internal_root"))
        and Path(ROOTS["internal_root"]).is_dir(),
    }
    if errs:
        resp["error"] = "; ".join(errs)
        return JSONResponse(resp, status_code=400)
    return JSONResponse(resp)


app.mount("/static", StaticFiles(directory=STATIC), name="static")
