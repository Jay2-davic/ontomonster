# SPDX-License-Identifier: BSD-3-Clause
"""Internal helpers that find and build workspaces for the API."""

import logging
from pathlib import Path

from fastapi.responses import FileResponse, JSONResponse

from ontomonster.project import parquet as pqs
from ontomonster.ontology_upload import onto_refcache as refcache
from ontomonster.api.state import ROOTS, STATE, _current
from ontomonster.project.model import Project, slugify
from ontomonster.project.io import import_project_from_text

logger = logging.getLogger("onto_monster")


TERM_EXTS = (".ttl", ".owl", ".rdf", ".n3", ".nt")


_RESERVED_DIRS = {
    "save",
    "refcache",
    "ontologies",
    "ttl",
    "_file_template",
    ".git",
}


def _ttl_workspaces(pr: "Project", taken: set) -> tuple[list, list]:
    """Read each ttl/ input as a workspace.

    Skip each slug that is already saved. The Parquet data wins, so the
    code never overwrites edits. Return (workspaces, filenames).
    """
    out, names = [], []
    for f in sorted(pr.ttl_dir.glob("*")):
        if f.suffix.lower() not in TERM_EXTS:
            continue
        names.append(f.name)
        slug = slugify(f.stem)
        if slug in taken:
            continue
        taken.add(slug)
        try:
            hint = "xml" if f.suffix.lower() in (".owl", ".rdf") else None
            proj = import_project_from_text(
                f.read_text(encoding="utf-8", errors="replace"), hint
            )
            out.append(
                {
                    "slug": slug,
                    "version": None,
                    "terms": proj.get("terms", []),
                    "cited": [],
                    "groups": proj.get("groups", []),
                    "versions": [],
                    "source": "ttl",
                    "file": f.name,
                }
            )
            logger.debug(
                "ttl: loaded %s -> %d terms", f.name,
                len(proj.get('terms', []))
            )
        except Exception as e:  # noqa: BLE001
            logger.debug("ttl: could not parse %s: %s", f.name, e)
    return out, names


def _is_org_folder(d) -> bool:
    """Return True if the folder is an org.

    An org is a folder that the user made with the convention. It is an
    org if it holds a real workspace, or if it has the org structure
    folders (<org>_consolidate or <org>_workspace). An org that the user
    made on purpose then appears, also if it is empty. A random folder
    with none of these is not an org.
    """
    try:
        subs = [c.name for c in d.iterdir() if c.is_dir()]
    except Exception:  # noqa: BLE001
        return False
    # The folder has the org structure that the README describes. It is
    # an org, also if it is empty.
    if any(
        n.endswith("_consolidate") or n.endswith("_workspace") for n in subs
    ):
        return True
    # Otherwise it is an org only if it holds real workspace content (a
    # term file or a save draft). Ignore the consolidate and template
    # artefacts.
    try:
        for p in d.rglob("*"):
            if any(
                part.endswith("_consolidate") or "template" in part.lower()
                for part in p.parts
            ):
                continue
            if not p.is_file():
                continue
            if p.suffix.lower() in TERM_EXTS and not _is_shacl_file(p.name):
                return True
            if (
                p.name.lower() in ("working.parquet", "history.parquet")
                and p.stat().st_size > 0
            ):
                return True
    except Exception:  # noqa: BLE001
        return False
    return False


def _list_orgs(pr: "Project") -> list:
    """Return the org folders of the Internal Ontology Location.

    Use _is_org_folder to decide. Exclude reserved folders and template
    folders.
    """
    out = []
    try:
        for d in sorted(pr.root.iterdir()):
            if (
                d.is_dir()
                and not _is_template_name(d.name)
                and _is_org_folder(d)
            ):
                out.append(d.name)
    except Exception:  # noqa: BLE001
        pass
    return out


def _is_shacl_file(name: str) -> bool:
    n = name.lower()
    return n.endswith("_shacl.ttl") or n.endswith(".shacl.ttl")


def _is_template_name(name: str) -> bool:
    n = name.lower()
    return (
        "template" in n
        or n in _RESERVED_DIRS
        or n.startswith(".")
        or n.endswith("_consolidate")
    )


def _emit_ws(out, pr, org, slug, folder, cand, wdir=None):
    """Add one workspace to the list.

    A save draft wins over the committed .ttl file. The draft comes from
    the save folder of the org (<org>/save/) or from the earlier pooled
    save. The argument folder is a display name.
    """
    draft = None
    try:
        # One save for each org.
        osd = (pr.root / org / "save") if org else None
        if osd and osd.is_dir():
            draft = pqs.load_working(osd, slug)
    except Exception:  # noqa: BLE001
        draft = None
    if draft is None:
        try:
            draft = pqs.load_working(
                pr.save_dir, slug
            )  # Fallback to the pooled save (before the migration).
        except Exception:  # noqa: BLE001
            draft = None
    if draft is None and cand is None:
        return False
    if draft is not None:
        out.append(
            {
                "slug": slug,
                "version": None,
                "draft": True,
                "terms": draft["terms"],
                "cited": draft.get("cited", []),
                "groups": draft.get("groups", []),
                "versions": [],
                "source": "working",
                "org": org,
                "folder": folder,
            }
        )
        logger.debug(
            "org:%s: restored draft %s -> %d terms", org,
            folder or slug, len(draft['terms'])
        )
        return True
    try:
        hint = "xml" if cand.suffix.lower() in (".owl", ".rdf") else None
        proj = import_project_from_text(
            cand.read_text(encoding="utf-8", errors="replace"), hint
        )
        out.append(
            {
                "slug": slug,
                "version": None,
                "terms": proj.get("terms", []),
                "cited": [],
                "groups": proj.get("groups", []),
                "versions": [],
                "source": "org",
                "org": org,
                "folder": folder,
                "file": cand.name,
            }
        )
        logger.debug(
            "org:%s: loaded %s -> %d terms", org, cand,
            len(proj.get('terms', []))
        )
        return True
    except Exception as e:  # noqa: BLE001
        logger.debug("org:%s: could not parse %s: %s", org, cand, e)
        return False


def _org_workspaces(pr: "Project", org: str, taken: set) -> list:
    """Find the workspaces of one org in <internal>/<org>/.

    The function finds workspaces in these places: the save folder of
    the org, the subfolders of the org, the <org>_workspace container,
    and the term files in the org folder. The five export formats of one
    workspace (.ttl, .rdf, .jsonld, .yaml and .shacl) count as one
    workspace. The .ttl file or term file is the source. A save draft
    wins. The function skips template, _consolidate and reserved
    folders.
    """
    out = []
    base = pr.root / org
    if not base.is_dir():
        logger.debug("org:%s: folder not found: %s", org, base)
        return out
    logger.debug(
        "org:%s: scanning %s -> %s", org, base,
        [p.name for p in sorted(base.iterdir())]
    )

    # 1) Collect drafts from EVERY save location under the org: the save
    # folder of the org (<org>/save), each nested save folder of a
    # workspace (<org>/**/save) and the earlier pooled save. Work that
    # an earlier model saved then still loads. From now on, the save
    # folder of the org is the canonical target.
    def _harvest(sd, label):
        try:
            slugs = set(pqs.list_working(sd)) | set(pqs.list_workspaces(sd))
        except Exception:  # noqa: BLE001
            return
        for slug in sorted(slugs):
            if slug in taken:
                continue
            w = None
            try:
                w = pqs.load_working(sd, slug) or pqs.load_version(sd, slug)
            except Exception:  # noqa: BLE001
                w = None
            if w and w.get("terms") is not None:
                out.append(
                    {
                        "slug": slug,
                        "version": None,
                        "draft": True,
                        "terms": w["terms"],
                        "cited": w.get("cited", []),
                        "groups": w.get("groups", []),
                        "versions": [],
                        "source": "working",
                        "org": org,
                        "folder": slug,
                    }
                )
                taken.add(slug)
                logger.debug(
                    "org:%s: restored '%s' from %s (%d terms)", org,
                    slug, label, len(w['terms'])
                )

    _harvest(base / "save", org + "/save")
    for sub in sorted(
        base.rglob("save")
    ):  # Each nested save folder of a workspace (earlier model).
        if sub.is_dir() and sub != base / "save":
            _harvest(sub, str(sub.relative_to(base)))
    _harvest(pr.save_dir, "pooled save")  # The earlier pooled save.
    # 2) Collect the committed .ttl workspaces that a draft did not
    # restore.
    _collect_ws(pr, org, base, taken, out, depth=0, is_org_root=True)
    if not out:
        logger.debug("org:%s: no workspaces found under %s", org, base)
    return out


def _collect_ws(pr, org, d, taken, out, depth=0, is_org_root=False):
    """Find the workspaces under d, with recursion.

    A folder with one or more term files is a workspace. Its five
    formats count as one. If the folder has many different stems, each
    stem is a workspace. A folder with no term files is a container. The
    function goes into it. This handles <org>/<ws>/,
    <org>/<container>/<ws>/ and files directly in <org>/.
    """
    if depth > 5:
        return
    try:
        children = sorted(d.iterdir())
    except Exception:  # noqa: BLE001
        return
    tfiles = [
        f
        for f in children
        if f.is_file()
        and f.suffix.lower() in TERM_EXTS
        and not _is_shacl_file(f.name)
    ]
    stems = {}
    for f in tfiles:
        stems.setdefault(f.stem, []).append(f)

    # A folder that is not the root is a WORKSPACE if it has term files
    # or a save draft. A folder with only a draft is work in progress
    # that the user saved but did not export. It must still load.
    if not is_org_root:
        slug0 = slugify(d.name)
        has_draft = False
        try:
            sd = d / "save"
            if sd.is_dir() and pqs.load_working(sd, slug0) is not None:
                has_draft = True
            elif pqs.load_working(pr.save_dir, slug0) is not None:
                has_draft = True
        except Exception:  # noqa: BLE001
            has_draft = False
        if (not stems) and has_draft and slug0 not in taken:
            cand = d / f"{d.name}.ttl"
            if _emit_ws(
                out,
                pr,
                org,
                slug0,
                d.name,
                cand if cand.is_file() else None,
                wdir=d,
            ):
                taken.add(slug0)
                logger.debug(
                    "org:%s: workspace '%s' (from save draft)", org,
                    d.name
                )
            return

    # The flat <org>_workspace container has the five files directly in
    # it. Each file stem is a workspace. The name of the workspace is
    # the stem, not the name of the container.
    is_flat_container = d.name.endswith("_workspace")

    if stems and not is_org_root and not is_flat_container:
        # A regular subfolder is a workspace, named by the folder. If it
        # has many stems, split it.
        if len(stems) == 1:
            slug = slugify(d.name)
            if slug not in taken:
                cand = d / f"{d.name}.ttl"
                if not cand.is_file():
                    cand = tfiles[0]
                if _emit_ws(out, pr, org, slug, d.name, cand, wdir=d):
                    taken.add(slug)
                    logger.info(
                        "[org:%s] workspace '%s' (%d ontology)",
                        org, d.name, len(stems)
                    )
        else:
            for stem, files in sorted(stems.items()):
                slug = slugify(stem)
                if slug in taken:
                    continue
                ttl = next(
                    (x for x in files if x.suffix.lower() == ".ttl"), files[0]
                )
                if _emit_ws(out, pr, org, slug, d.name, ttl, wdir=d):
                    taken.add(slug)
            logger.info(
                "[org:%s] '%s' held %d ontologies -> separate workspaces",
                org, d.name, len(stems)
            )
        return  # A workspace folder is a leaf. Do not go further into it.

    if stems and (is_org_root or is_flat_container):
        # Files directly in the org root or in the <org>_workspace
        # container: each stem is a workspace.
        for stem, files in sorted(stems.items()):
            slug = slugify(stem)
            if slug in taken:
                continue
            ttl = next(
                (x for x in files if x.suffix.lower() == ".ttl"), files[0]
            )
            if _emit_ws(
                out, pr, org, slug, stem, ttl, wdir=d
            ):  # The folder hint is the stem.
                taken.add(slug)
        if is_flat_container:
            logger.debug(
                "[org:%s] '%s' (flat) -> %d workspace(s)",
                org, d.name, len(stems)
            )
            # The flat container is the store of workspaces. Do not go
            # further into it.
            return

    # Org root: each term file placed directly here becomes a workspace.
    if stems and is_org_root:
        for stem, files in sorted(stems.items()):
            slug = slugify(stem)
            if slug in taken:
                continue
            ttl = next(
                (x for x in files if x.suffix.lower() == ".ttl"), files[0]
            )
            if _emit_ws(out, pr, org, slug, "", ttl, wdir=d):
                taken.add(slug)

    # A container has no term files, or it is the org root. Go into each
    # subfolder that is not reserved.
    for sub in children:
        if (
            sub.is_dir()
            and not _is_template_name(sub.name)
            and sub.name not in ("save", "refcache")
        ):
            _collect_ws(pr, org, sub, taken, out, depth + 1, is_org_root=False)


def _ref_sources(pr) -> list:
    """Return the reference files to cache.

    They are the files of the reference-ontologies repo
    (ROOTS["reference_root"]/reference_ontos) and any earlier
    ontologies/ folder of a project. The app ships no bundled files.
    """
    src = []
    rr = ROOTS.get("reference_root", "")
    if rr:
        rdir = Path(rr) / "reference_ontos"
        base = rdir if rdir.is_dir() else Path(rr)
        for f in sorted(base.glob("*")):
            if f.suffix.lower() in TERM_EXTS:
                src.append(
                    {
                        "path": str(f),
                        "source": "reference-repo",
                        "role": "mid-level",
                    }
                )
    try:
        for f in sorted(pr.ontologies_dir.glob("*")):
            if f.suffix.lower() in TERM_EXTS:
                src.append(
                    {"path": str(f), "source": "project", "role": "mid-level"}
                )
    except Exception:  # noqa: BLE001
        pass
    ref_count = sum(1 for s in src if s["source"] == "reference-repo")
    logger.debug(
        "ref_sources: found %d files from reference-repo", ref_count
    )
    return src


def _loaded_namespaces(pr) -> dict:
    """Return the merged map of prefix to IRI from the loaded reference
    ontologies.

    The map has the real @prefix and xmlns declarations, from the
    refcache. This is the source of namespaces (ground truth) for export
    and resolution. The code has no hard-coded guesses.
    """
    out = {}
    try:
        for rec in refcache.build(
            pr.refcache_dir, _ref_sources(pr), parse=False
        ):
            for p, n in (rec.get("namespaces") or {}).items():
                if p and n:
                    out.setdefault(p, n)
    except Exception as e:  # noqa: BLE001
        logger.debug("ns: could not read loaded namespaces: %s", e)
    return out


def _consolidate(pr):
    """Write the consolidated bundle of the selected org
    (<org>/<org>_consolidate/).

    The bundle is the union of the workspaces of the org. If no org is
    selected, use the earlier top-level universal/ folder. Return the
    result of the writer, or None.
    """
    org = STATE.get("org")
    prefixes = _loaded_namespaces(pr)
    if not org:
        from ontomonster.export.assemble import write_universal

        return write_universal(pr, prefixes=prefixes)
    from ontomonster.export.assemble import write_consolidate

    wss = _org_workspaces(pr, org, set())
    seen, terms, maxv = set(), [], "0.1"
    for w in wss:
        v = w.get("version") or "0.1"
        for t in w.get("terms") or []:
            if t.get("name") and t["name"] not in seen:
                seen.add(t["name"])
                terms.append(t)
    return write_consolidate(pr, org, terms, version=maxv, prefixes=prefixes)


def _status(include_refs: bool = True, scan_org: bool = True) -> dict:
    pr = _current()
    if not pr:
        return {"open": False}
    refs = []
    if include_refs:
        refs = refcache.build(pr.refcache_dir, _ref_sources(pr), parse=False)
    # Light mode: return just refs, skip workspace scan.
    if not scan_org:
        return {
            "open": True,
            "project": pr.to_dict(),
            "references": refs,
            "light": True,
        }
    workspaces, taken = [], set()
    working = pqs.list_working(pr.save_dir)
    hist = pqs.list_workspaces(pr.save_dir)
    order = list(hist) + [w for w in working if w not in hist]
    for slug in order:
        taken.add(slug)
        w = pqs.load_working(pr.save_dir, slug)
        if w is not None:
            lv = pqs.latest_version(pr.save_dir, slug)
            workspaces.append(
                {
                    "slug": slug,
                    "version": pqs.next_version(lv),
                    "draft": True,
                    "terms": w["terms"],
                    "cited": w["cited"],
                    "groups": w.get("groups", []),
                    "versions": pqs.list_versions(pr.save_dir, slug),
                    "source": "working",
                }
            )
        else:
            d = pqs.load_version(pr.save_dir, slug)
            workspaces.append(
                {
                    "slug": slug,
                    "version": d["version"],
                    "terms": d["terms"],
                    "cited": d["cited"],
                    "groups": d.get("groups", []),
                    "versions": pqs.list_versions(pr.save_dir, slug),
                    "source": "saved",
                }
            )
    org = STATE.get("org")
    if org:
        workspaces.extend(_org_workspaces(pr, org, taken))
        ttl_inputs = []
    else:
        ttl_ws, ttl_inputs = _ttl_workspaces(pr, taken)
        workspaces.extend(ttl_ws)
    return {
        "open": True,
        "project": pr.to_dict(),
        "references": refs,
        "workspaces": workspaces,
        "ttl_inputs": ttl_inputs,
        "org": org,
        "orgs": _list_orgs(pr),
    }


def _ws_save_dir(
    pr: "Project", org: str, slug: str = None, folder: str = None
):
    """Return the save folder of an org: <internal>/<org>/save.

    This folder holds all workspaces of the org. The workspace slug is
    the key. If no org is selected, return the pooled folder
    pr.save_dir.
    """
    if org:
        return pr.root / org / "save"
    return pr.save_dir


def _export_workspace_impl(pr, slug, sd, b, org):
    """Implementation of workspace export. Called from threadpool."""
    try:
        w = pqs.load_working(sd, slug)
        if w and w["terms"]:
            pqs.save_version(
                sd, slug, w["terms"], "minor", w["cited"], w.get("groups", [])
            )
        data = pqs.load_version(sd, slug)  # Load the latest version.
        if not data or not data.get("terms"):
            return JSONResponse(
                {"error": f"Nothing to export for '{slug}'."}, status_code=400
            )
        from ontomonster.export.assemble import _write_unit, write_universal

        ref_ns = _loaded_namespaces(
            pr
            # Prefix to IRI map from the loaded reference ontologies
            # (ground truth).
        )
        pd = {"prefix": pr.prefix, "iri": pr.namespace, "terms": data["terms"]}
        org = STATE.get("org")
        # Write the five files FLAT into the <org>_workspace/ container
        # of the org, named <slug>.*. There is no subfolder for each
        # workspace. If the org has no container, use the org root.
        if org:
            container = pr.root / org / f"{org}_workspace"
            out_root = container if container.is_dir() else (pr.root / org)
        else:
            out_root = pr.root
        out_slug = b.get("folder") or slug
        mod = _write_unit(
            out_root,
            out_slug,
            pd,
            pr.prefix,
            pr.namespace,
            f"{pr.base_iri}/{out_slug}",
            data.get("version") or "0.1",
            pr.ontologies_dir,
            imports=[pr.base_iri],
            prefixes=ref_ns,
            flat=True,
        )
        # Refresh the consolidated bundle (the union of all workspaces)
        # as a SECONDARY effect. If another workspace has invalid
        # identifiers, this export must not fail. Report a warning
        # instead.
        uni, uni_err = None, None
        try:
            uni = _consolidate(pr)
            if uni and uni.get("excluded"):
                ex = uni["excluded"]
                uni_err = (
                    (
                        "universal/ refreshed, but %d term(s) from other "
                        "workspaces were excluded "
                        "because they aren't valid IRIs: " % len(ex)
                    )
                    + "; ".join(ex[:8])
                    + (" \u2026" if len(ex) > 8 else "")
                )
        except Exception as ue:
            uni_err = str(ue)
        return {
            "slug": slug,
            "module": mod,
            "universal": uni,
            "universal_error": uni_err,
            "valid": mod.get("valid", True)
            and (uni.get("valid", True) if uni else True),
            "modules": [mod],
        }
    except Exception as e:  # noqa: BLE001
        return {"error": str(e)}


_CONTAINERISH = ("_workspace", "_consolidate")


def _find_ws_dir(pr, org, slug, folder=None):
    """Find the real folder of a workspace under <org>.

    Prefer an exact folder name (the hint). Otherwise match by slug.
    Never return a container (*_workspace or *_consolidate) or a
    reserved or save folder. Return the match that is nearest to the org
    root.
    """
    base = pr.root / org
    if not base.is_dir():
        return None
    matches = []
    for d in base.rglob("*"):
        if (
            not d.is_dir()
            or d.name in ("save", "refcache")
            or _is_template_name(d.name)
        ):
            continue
        if d.name.endswith(_CONTAINERISH):
            continue
        if (folder and d.name == folder) or slugify(d.name) == slug:
            matches.append(d)
    if not matches:
        return None
    matches.sort(
        key=lambda p: len(p.relative_to(base).parts)
    )  # Nearest to the root first.
    return matches[0]


def project_file(path: str):
    pr = _current()
    if not pr:
        return JSONResponse({"error": "No project open."}, status_code=400)
    p = (pr.root / path).resolve()
    if pr.root not in p.parents or not p.is_file():
        return JSONResponse({"error": "not found"}, status_code=404)
    return FileResponse(p)
