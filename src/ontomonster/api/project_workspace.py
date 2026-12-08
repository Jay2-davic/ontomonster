# SPDX-License-Identifier: BSD-3-Clause
"""Project lifecycle and workspace API routes."""

# Standard library
import logging
import shutil
from pathlib import Path

# Third party
from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool

# Local
from ontomonster.project import parquet as pqs
from ontomonster.ontology_upload import onto_refcache as refcache
from ontomonster.ontology_upload.onto_meta import _load_sources_yaml
from ontomonster.api._workspace import (
    _consolidate,
    _find_ws_dir,
    _list_orgs,
    _ref_sources,
    _status,
    _ws_save_dir,
    TERM_EXTS,
)
from ontomonster.api.errors import make_error_response
from ontomonster.api.state import (
    ROOTS,
    STATE,
    _current,
    _persist_state,
    _remember,
)
from ontomonster.project.model import (
    Project,
    ProjectError,
    default_namespace,
    slugify,
)

router = APIRouter()
logger = logging.getLogger("onto_monster")


@router.get("/health")
def health():
    """Health check endpoint. Returns status=ok if server is running."""
    return {"status": "ok"}


@router.get("/ready")
def ready():
    """Readiness check endpoint. Returns ready=true if server is ready
    to serve requests (refcache loaded, etc.).
    """
    pr = _current()
    if not pr:
        return JSONResponse(
            {"ready": False, "reason": "no project loaded"},
            status_code=503
        )
    # Check if refcache has been built
    try:
        refs = refcache.build(
            pr.refcache_dir, _ref_sources(pr), parse=False
        )
        has_refs = len(refs) > 0
    except Exception:  # noqa: BLE001
        has_refs = False
    return {
        "ready": True,
        "refcache_loaded": has_refs,
        "project_root": str(pr.root),
    }


@router.post("/api/shutdown")
async def shutdown():
    """Stop the local server in a controlled way, so that the Exit
    button can quit the app.
    """
    import os
    import signal
    import threading
    import time

    def _stop():
        time.sleep(0.3)  # Let the HTTP response finish first.
        os.kill(
            os.getpid(), signal.SIGINT
        )  # uvicorn treats SIGINT as a clean shutdown.

    threading.Thread(target=_stop, daemon=True).start()
    return {"ok": True}


@router.post("/api/project/new")
async def project_new(req: Request):
    b = await req.json()
    try:
        pr = Project.create(
            b.get("parent", ""),
            b.get("name", ""),
            b.get("prefix") or None,
            b.get("namespace") or None,
        )
        STATE["project"] = pr
        _remember(pr)
        return JSONResponse(_status())
    except ProjectError as e:
        return make_error_response(
            str(e), code="PROJECT_CREATE_ERROR", status_code=400
        )
    except (OSError, IOError) as e:
        # File system errors creating project structure.
        return make_error_response(
            str(e),
            detail="File system error",
            code="FILE_SYSTEM_ERROR",
            status_code=500
        )


@router.post("/api/project/open")
async def project_open(req: Request):
    b = await req.json()
    try:
        # Project.open reads files from disk. Run it in the threadpool
        # so the event loop stays free for other requests.
        STATE["project"] = await run_in_threadpool(
            Project.open, b.get("path", "")
        )
        _remember(STATE["project"])
        return JSONResponse(_status())
    except ProjectError as e:
        return make_error_response(
            str(e), code="PROJECT_OPEN_ERROR", status_code=400
        )
    except (FileNotFoundError, OSError, IOError) as e:
        # File not found or file system error opening project.
        return make_error_response(
            str(e),
            detail="Could not open project",
            code="FILE_SYSTEM_ERROR",
            status_code=500
        )


@router.post("/api/project/suggest")
async def project_suggest(req: Request):
    b = await req.json()
    name = b.get("name", "")
    docs = Path.home() / "Documents"
    parent = docs if docs.is_dir() else Path.home()
    return JSONResponse(
        {
            "slug": slugify(name),
            "prefix": slugify(name),
            "namespace": default_namespace(name),
            "parent": str(parent),
        }
    )


@router.post("/api/project/load")
async def project_load(req: Request):
    """Mode 1, load existing.

    The user selects a Reference Ontology Location and an Internal
    Ontology Location. The app opens the internal location directly as
    the working project (no project.toml). The references load from the
    reference location. The app REBUILDS the refcache. It does not
    restore it. The app restores the save/ data.
    """
    b = await req.json()
    ref = (
        b.get("reference_location") or ROOTS.get("reference_root") or ""
    ).strip()
    intl = (
        b.get("internal_location") or ROOTS.get("internal_root") or ""
    ).strip()
    if not intl or not Path(intl).is_dir():
        return JSONResponse(
            {"error": f"Internal Ontology Location is not a folder: {intl}"},
            status_code=400,
        )
    if ref and not Path(ref).is_dir():
        return JSONResponse(
            {"error": f"Reference Ontology Location is not a folder: {ref}"},
            status_code=400,
        )
    ROOTS["reference_root"], ROOTS["internal_root"] = ref, intl
    pr = Project(Path(intl), {})  # The internal location IS the working root.
    (pr.save_dir).mkdir(parents=True, exist_ok=True)
    (pr.refcache_dir).mkdir(parents=True, exist_ok=True)
    STATE["project"] = pr
    STATE["org"] = None
    _persist_state(pr)
    # Rebuild the refcache automatically. The build runs in a background
    # thread and uses change detection: unchanged files are skipped
    # (mtime/size), new and changed files are parsed, and deleted files
    # are removed. Do NOT wait for the slow parse here. Return at once
    # with a quick status (parse=False). The client shows the progress
    # overlay while the build runs.
    # Scanning the reference folders and reading sources.yaml is disk
    # I/O. Run it in the threadpool so the event loop is not blocked.
    sources = await run_in_threadpool(_ref_sources, pr)
    # Built-in plus external sources.yaml, for declared prefixes
    sources_yaml_data = await run_in_threadpool(_load_sources_yaml)
    # No auto-rebuild - user controls rebuild via force rebuild checkbox
    # refcache.build_async(pr.refcache_dir, sources, sources_yaml_data)
    return JSONResponse(_status())


@router.post("/api/project/create-structure")
async def project_create_structure(req: Request):
    """Mode 2, start a new project.

    Create the empty folder structure at both locations. The reference
    location gets reference_ontos/ and archive_ontos/. The internal
    location gets save/ and refcache/. Then open the internal location
    as the working project.
    """
    b = await req.json()
    ref = (b.get("reference_location") or "").strip()
    intl = (b.get("internal_location") or "").strip()
    if not ref or not intl:
        return JSONResponse(
            {
                "error": (
                    "Both a Reference and an Internal Ontology Location "
                    "are required."
                )
            },
            status_code=400,
        )
    made = []
    for base, subs in (
        (ref, ("reference_ontos", "archive_ontos")),
        (intl, ("save", "refcache")),
    ):
        root = Path(base).expanduser()
        root.mkdir(parents=True, exist_ok=True)
        for s in subs:
            (root / s).mkdir(parents=True, exist_ok=True)
            made.append(str(root / s))
    ROOTS["reference_root"], ROOTS["internal_root"] = str(
        Path(ref).expanduser()
    ), str(Path(intl).expanduser())
    pr = Project(Path(intl).expanduser(), {})
    STATE["project"] = pr
    _persist_state(pr)
    return JSONResponse({"created": made, **_status()})


@router.get("/api/orgs")
def orgs_list():
    pr = _current()
    if not pr:
        return JSONResponse({"open": False, "orgs": [], "org": None})
    return JSONResponse(
        {"open": True, "orgs": _list_orgs(pr), "org": STATE.get("org")}
    )


@router.post("/api/org/select")
async def org_select(req: Request):
    """Switch the org level.

    The function clears the current set and loads ONLY the workspaces of
    this org. Two orgs never mix. Pass an empty org to clear the
    selection.
    """
    pr = _current()
    if not pr:
        return JSONResponse(
            {"error": "No internal location loaded."}, status_code=400
        )
    b = await req.json()
    org = (b.get("org") or "").strip()
    if org and not (pr.root / org).is_dir():
        return JSONResponse(
            {"error": f"Org level not found: {org}"}, status_code=400
        )
    STATE["org"] = org or None
    return JSONResponse(_status())


@router.get("/api/project/status")
async def project_status(req: Request):
    """Get project status. Pass light=1 or light=true to skip org scan."""
    light_param = req.query_params.get("light", "")
    light = light_param in ("1", "true")
    return JSONResponse(_status(include_refs=True, scan_org=not light))


@router.post("/api/project/namespace")
async def project_namespace(req: Request):
    """Set the prefix and namespace of the open project and save them.

    This is the one IRI base for all exported terms. It applies from the
    next export.
    """
    b = await req.json()
    pr = STATE.get("project")
    if not pr:
        return make_error_response(
            "No project open", code="NO_PROJECT", status_code=400
        )
    try:
        pr.set_identity(b.get("prefix"), b.get("namespace"))
        return JSONResponse(_status())
    except ProjectError as e:
        return make_error_response(
            str(e),
            code="NAMESPACE_SET_ERROR",
            status_code=400
        )


@router.post("/api/project/browse")
async def project_browse(req: Request):
    """Open a native OS folder picker on the machine that runs the app.

    Return the absolute path that the user chooses. The function runs
    tkinter in a short-lived subprocess. It never touches the event loop
    of the server. An empty path means that the user cancelled.
    """
    try:
        b = await req.json()
    except Exception:  # noqa: BLE001
        b = {}
    import subprocess
    import sys

    title = (b.get("title") or "Select folder").replace('"', "'")
    initial = b.get("initial") or str(Path.cwd())
    code = (
        "import tkinter as tk\n"
        "from tkinter import filedialog\n"
        "r=tk.Tk();r.withdraw()\n"
        "try:\n r.attributes('-topmost',True)\nexcept Exception:\n pass\n"
        "r.update()\n"
        "p=filedialog.askdirectory(title=%r, initialdir=%r, mustexist=False)\n"
        "r.destroy()\n"
        "print(p or '')\n" % (title, initial)
    )
    try:
        out = subprocess.run(
            [sys.executable, "-c", code],
            capture_output=True,
            text=True,
            timeout=600,
        )
    except Exception as e:  # noqa: BLE001
        return JSONResponse(
            {"error": f"Folder picker unavailable: {e}"}, status_code=500
        )
    if out.returncode != 0:
        msg = (out.stderr or "").strip().splitlines()[-1:] or ["unknown error"]
        return JSONResponse(
            {"error": f"Folder picker failed: {msg[0]}"}, status_code=500
        )
    return JSONResponse({"path": out.stdout.strip()})


@router.post("/api/project/refresh")
def project_refresh():
    pr = _current()
    if not pr:
        return JSONResponse({"error": "No project open."}, status_code=400)
    logger.debug("project: refresh: re-scanning ontologies/ and ttl/")
    return JSONResponse(_status())


@router.post("/api/project/save")
async def project_save(req: Request):
    pr = _current()
    if not pr:
        return JSONResponse({"error": "No project open."}, status_code=400)
    b = await req.json()
    ws = slugify(b.get("workspace", "workspace"))
    org = STATE.get("org")

    def _do_save():
        sd = _ws_save_dir(
            pr, org, ws, folder=b.get("folder")
        )  # The save folder of the org. No pooling across orgs.
        sd.mkdir(parents=True, exist_ok=True)
        info = pqs.save_working(
            sd, ws, b.get("terms", []), b.get("groups", []), b.get("cited", [])
        )
        info["status"] = _status(include_refs=False)
        return info

    try:
        result = await run_in_threadpool(_do_save)
        return JSONResponse(result)
    except Exception as e:  # noqa: BLE001
        return JSONResponse({"error": str(e)}, status_code=500)


@router.get("/api/project/versions/{workspace}")
def project_versions(workspace: str):
    pr = _current()
    if not pr:
        return JSONResponse({"error": "No project open."}, status_code=400)
    return JSONResponse(pqs.list_versions(pr.save_dir, slugify(workspace)))


@router.post("/api/project/load-version")
async def project_load_version(req: Request):
    pr = _current()
    if not pr:
        return JSONResponse({"error": "No project open."}, status_code=400)
    b = await req.json()
    return JSONResponse(
        pqs.load_version(
            pr.save_dir, slugify(b.get("workspace", "")), b.get("version")
        )
    )


@router.post("/api/project/rebuild")
async def project_rebuild(req: Request):
    """Rebuild everything from a clean state.

    The function writes again every current workspace folder and the
    universal output, from the current data only. It removes the stale
    output folders of workspaces that no longer exist. This gives the
    cleanest and newest ontology, with no old artefacts.
    """
    pr = _current()
    if not pr:
        return JSONResponse({"error": "No project open."}, status_code=400)
    b = await req.json()
    incoming = b.get("workspaces") or []
    from ontomonster.export.assemble import _write_unit, write_universal

    current = []
    for (
        w
        # Save the current data of the app as a new working copy and
        # version.
    ) in incoming:
        slug = slugify(w.get("name", "workspace"))
        terms = w.get("terms") or []
        if not terms:
            continue
        pqs.save_working(
            pr.save_dir, slug, terms, w.get("groups", []), w.get("cited", [])
        )
        pqs.save_version(
            pr.save_dir,
            slug,
            terms,
            "minor",
            w.get("cited", []),
            w.get("groups", []),
        )
        current.append(slug)
    if not current:
        current = list(pqs.list_working(pr.save_dir))
    try:
        modules = []
        for slug in current:
            data = pqs.load_working(pr.save_dir, slug) or pqs.load_version(
                pr.save_dir, slug
            )
            if not data or not data.get("terms"):
                continue
            pd = {
                "prefix": pr.prefix,
                "iri": pr.namespace,
                "terms": data["terms"],
            }
            modules.append(
                _write_unit(
                    pr.root,
                    slug,
                    pd,
                    pr.prefix,
                    pr.namespace,
                    f"{pr.base_iri}/{slug}",
                    data.get("version") or "0.1",
                    pr.ontologies_dir,
                    imports=[pr.base_iri],
                )
            )
        uni = _consolidate(pr)
        # Remove the stale GENERATED workspace folders. They are not
        # reserved and not current, and they hold artefacts.
        reserved = {
            "save",
            "ttl",
            "ontologies",
            "refcache",
            "universal",
            "exports",
        }
        removed = []
        for d in pr.root.iterdir():
            if not d.is_dir() or d.name in reserved or d.name in current:
                continue
            if (d / f"{d.name}.ttl").exists() or (
                d / f"{d.name}.yaml"
            ).exists():
                shutil.rmtree(d, ignore_errors=True)
                removed.append(d.name)
        return JSONResponse(
            {
                "written": [m["slug"] for m in modules],
                "modules": modules,
                "universal": uni,
                "removed": removed,
                "valid": all(m.get("valid", True) for m in modules)
                and uni.get("valid", True),
            }
        )
    except Exception as e:  # noqa: BLE001
        return JSONResponse({"error": str(e)}, status_code=500)


@router.post("/api/project/move-workspace")
async def project_move_workspace(req: Request):
    """Move a workspace from one org to another org.

    Move its folder (with its save/) to <to_org>/. For a workspace that
    has files only, move its term files. For a workspace that is only a
    save draft, move the draft. Update the consolidated bundle of both
    orgs.
    """
    import shutil

    pr = _current()
    if not pr:
        return JSONResponse({"error": "No project open."}, status_code=400)
    b = await req.json()
    slug = slugify(b.get("workspace") or b.get("folder") or "")
    from_org = (b.get("from_org") or STATE.get("org") or "").strip()
    to_org = (b.get("to_org") or "").strip()
    if not slug or not from_org or not to_org:
        return JSONResponse(
            {"error": "Need workspace, from_org and to_org."}, status_code=400
        )
    if from_org == to_org:
        return JSONResponse({"ok": True, "unchanged": True})
    tgt_parent = pr.root / to_org
    tgt_parent.mkdir(parents=True, exist_ok=True)
    moved = None
    src = _find_ws_dir(pr, from_org, slug, folder=(b.get("folder") or None))
    try:
        if src and src.is_dir():  # A workspace with a folder.
            dest = tgt_parent / src.name
            if dest.exists():
                return JSONResponse(
                    {"error": f"'{src.name}' already exists in {to_org}."},
                    status_code=409,
                )
            shutil.move(str(src), str(dest))
            moved = str(dest)
        # No folder: use the files if there are any. Otherwise it is a
        # draft only.
        else:
            files = [
                f
                for f in (pr.root / from_org).rglob("*")
                if f.is_file()
                and f.suffix.lower() in TERM_EXTS
                and slugify(f.stem) == slug
            ]
            if files:
                for f in files:
                    dest = tgt_parent / f.name
                    if dest.exists():
                        return JSONResponse(
                            {
                                "error": (
                                    f"'{f.name}' already exists "
                                    f"in {to_org}."
                                )
                            },
                            status_code=409,
                        )
                    shutil.move(str(f), str(dest))
                moved = str(tgt_parent)
            else:
                # A draft only: find the save entry anywhere under
                # from_org and move it to <to_org>/save.
                draft, src_save = None, None
                for sd in (
                    [pr.root / from_org / "save"]
                    + list((pr.root / from_org).rglob("save"))
                    + [pr.save_dir]
                ):
                    try:
                        if sd.is_dir():
                            d = pqs.load_working(sd, slug)
                            if d and d.get("terms") is not None:
                                draft, src_save = d, sd
                                break
                    except Exception:  # noqa: BLE001
                        pass
                if not draft:
                    return JSONResponse(
                        {
                            "error": (
                                f"Workspace '{slug}' not found in "
                                f"{from_org} (no folder, file, or "
                                "save draft)."
                            )
                        },
                        status_code=404,
                    )
                (tgt_parent / "save").mkdir(parents=True, exist_ok=True)
                pqs.save_working(
                    tgt_parent / "save",
                    slug,
                    draft["terms"],
                    draft.get("groups", []),
                    draft.get("cited", []),
                )
                try:
                    pqs.delete_workspace(src_save, slug)
                except Exception:  # noqa: BLE001
                    pass
                moved = str(tgt_parent / "save") + " (draft)"
    except Exception as e:  # noqa: BLE001
        return JSONResponse({"error": f"Move failed: {e}"}, status_code=500)
    logger.debug("move: %s: %s -> %s  (%s)", slug, from_org, to_org, moved)
    # Update the consolidated bundle of both orgs (best effort).
    for o in (from_org, to_org):
        try:
            STATE["org"] = o
            _consolidate(pr)
        except Exception as ce:  # noqa: BLE001
            logger.debug("move: consolidate %s warning: %s", o, ce)
    STATE["org"] = (
        # Stay in the source org. Its remaining workspaces stay visible.
        from_org
    )
    return JSONResponse(
        {
            "ok": True,
            "moved": slug,
            "from_org": from_org,
            "to_org": to_org,
            **_status(),
        }
    )


@router.post("/api/project/rename-workspace")
async def project_rename_workspace(req: Request):
    """Save a workspace rename in every place that uses the slug as key.

    The places are: the Parquet data (history versions and working
    copy), the source ttl input file, the exported module folder
    <project>/<slug>/ and the universal/ folder (rebuilt). The server
    makes a slug of the old name and of the new name.
    """
    pr = _current()
    if not pr:
        return JSONResponse({"error": "No project open."}, status_code=400)
    b = await req.json()
    old = slugify(b.get("old", ""))
    new = slugify(b.get("new", ""))
    if not old or not new:
        return JSONResponse(
            {"error": "Need both old and new names."}, status_code=400
        )
    if old == new:
        return JSONResponse({"ok": True, "slug": new, "unchanged": True})
    known = set(pqs.list_workspaces(pr.save_dir)) | set(
        pqs.list_working(pr.save_dir)
    )
    for f in pr.ttl_dir.glob("*"):
        if f.suffix.lower() in TERM_EXTS:
            known.add(slugify(f.stem))
    if old not in known:
        return JSONResponse(
            {"error": f"No workspace '{old}'."}, status_code=404
        )
    if new in known:
        return JSONResponse(
            {"error": f"A workspace named '{new}' already exists."},
            status_code=409,
        )
    result = {"from": old, "to": new}
    # 1) Parquet: history versions and working copy.
    result["parquet"] = pqs.rename_workspace(pr.save_dir, old, new)
    # 2) The source ttl input. Without this step, the old name returns
    # at the next load.
    for f in list(pr.ttl_dir.glob("*")):
        if f.suffix.lower() in TERM_EXTS and slugify(f.stem) == old:
            try:
                f.rename(f.with_name(new + f.suffix))
                result["ttl_renamed"] = True
            except Exception as fe:  # noqa: BLE001
                result["ttl_error"] = str(fe)
    # 3) The exported module folder <project>/<slug>/.
    oldf, newf = pr.root / old, pr.root / new
    try:
        if oldf.is_dir() and pr.root in oldf.parents:
            if newf.exists():
                result["folder_error"] = f"'{new}' folder already exists"
            else:
                oldf.rename(newf)
                result["folder_renamed"] = True
    except Exception as fe:  # noqa: BLE001
        result["folder_error"] = str(fe)
    # 4) Rebuild universal/, so that the paths and terms follow the new
    # slug (best effort).
    try:
        from ontomonster.export.assemble import write_universal

        result["universal"] = _consolidate(pr)
    except Exception as ue:  # noqa: BLE001
        result["universal_error"] = str(ue)
    return JSONResponse({"ok": True, "slug": new, **result})


@router.post("/api/project/delete-workspace")
async def project_delete_workspace(req: Request):
    """Delete a workspace for good.

    The function deletes the Parquet versions and the working copy, the
    exported module folder (<project>/<slug>/) and the contribution to
    universal/ (it rebuilds the folder without the workspace). This is
    destructive and cannot be reversed. The client must have asked for
    confirmation two times.
    """
    import shutil

    pr = _current()
    if not pr:
        return JSONResponse({"error": "No project open."}, status_code=400)
    b = await req.json()
    slug = slugify(b.get("name", ""))
    if not slug:
        return JSONResponse(
            {"error": "No workspace name given."}, status_code=400
        )
    known = set(pqs.list_workspaces(pr.save_dir)) | set(
        pqs.list_working(pr.save_dir)
    )
    if slug not in known:
        return JSONResponse(
            {"error": f"No workspace '{slug}' to delete."}, status_code=404
        )

    def _do_delete():
        removed = {
            "parquet": None,
            "folder": False,
            "universal": None,
            "universal_error": None,
        }
        # 1) Parquet: history versions and working copy.
        removed["parquet"] = pqs.delete_workspace(pr.save_dir, slug)
        # 2) The exported module folder <project>/<slug>/.
        folder = pr.root / slug
        try:
            if folder.is_dir() and pr.root in folder.parents:
                shutil.rmtree(folder)
                removed["folder"] = True
        except Exception as fe:  # noqa: BLE001
            removed["folder_error"] = str(fe)
        # 3) Refresh universal/, so that the terms of the deleted workspace
        # go out (best effort).
        try:
            from ontomonster.export.assemble import write_universal

            uni = _consolidate(pr)
            removed["universal"] = uni
            if uni and uni.get("excluded"):
                removed["universal_error"] = (
                    "universal/ rebuilt; %d term(s) from other workspaces "
                    "still excluded as invalid IRIs." % len(uni["excluded"])
                )
        except Exception as ue:  # noqa: BLE001
            removed["universal_error"] = str(ue)
        return {"deleted": slug, **removed, "status": _status()}

    try:
        result = await run_in_threadpool(_do_delete)
        return JSONResponse(result)
    except Exception as e:  # noqa: BLE001
        return JSONResponse({"error": str(e)}, status_code=500)
