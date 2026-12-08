"""Export API routes."""

# Third party
from fastapi import APIRouter, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse

# Local
from ontomonster.project import parquet as pqs
from ontomonster.api._workspace import (
    _export_workspace_impl,
    _ws_save_dir,
)
from ontomonster.api.state import STATE, _current, _get_org_lock
from ontomonster.export.assemble import assemble
from ontomonster.project.model import slugify
from ontomonster.project.io import project_to_turtle

router = APIRouter()


@router.post("/api/project/export")
def project_export():
    pr = _current()
    if not pr:
        return JSONResponse({"error": "No project open."}, status_code=400)
    org = STATE.get("org")

    # Same org lock as export-workspace, so the two cannot overlap.
    lock = _get_org_lock(org or "_default")
    with lock:
        try:
            for ws in pqs.list_working(
                pr.save_dir
            ):  # Make a version from each draft.
                w = pqs.load_working(pr.save_dir, ws)
                if w and w["terms"]:
                    pqs.save_version(
                        pr.save_dir,
                        ws,
                        w["terms"],
                        "minor",
                        w["cited"],
                        w.get("groups", []),
                    )
            return JSONResponse(assemble(pr))
        except Exception as e:  # noqa: BLE001
            return JSONResponse({"error": str(e)}, status_code=500)


@router.post("/api/project/export-workspace")
async def project_export_workspace(req: Request):
    """Export ONLY the named workspace.

    The function makes a version from the working draft of the workspace
    and writes only the files of this workspace. The other workspaces
    stay unchanged. A problem in another workspace then cannot block or
    damage this export.
    """
    pr = _current()
    if not pr:
        return JSONResponse({"error": "No project open."}, status_code=400)
    b = await req.json()
    slug = slugify(b.get("name") or b.get("workspace") or "workspace")
    org = STATE.get("org")

    # Acquire org lock to prevent overlapping exports.
    lock = _get_org_lock(org or "_default")

    def _do_export():
        with lock:
            sd = _ws_save_dir(
                pr, org, slug, folder=b.get("folder")
            )  # The save folder of the org.
            return _export_workspace_impl(pr, slug, sd, b, org)

    try:
        # Run the export in a threadpool so the server stays responsive.
        result = await run_in_threadpool(_do_export)
        return JSONResponse(result)
    except Exception as e:  # noqa: BLE001
        return JSONResponse({"error": str(e)}, status_code=500)


@router.post("/api/serialize")
async def serialize_ep(req: Request):
    b = await req.json()
    project = b.get("project", b)
    try:
        return JSONResponse(
            {"turtle": project_to_turtle(project, b.get("prefixes"))}
        )
    except Exception as e:  # noqa: BLE001
        return JSONResponse({"error": str(e)})
