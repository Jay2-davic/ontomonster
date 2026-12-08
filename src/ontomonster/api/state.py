# SPDX-License-Identifier: BSD-3-Clause
"""Shared state of the OntoMonster API: open project, roots and locks."""

import json
import logging
import threading
from pathlib import Path

from ontomonster.project.model import Project

logger = logging.getLogger("onto_monster")


# Store the state outside the repo. A write to it then never starts the
# --reload watcher.
STATE_FILE = Path.home() / ".ontomonster-state.json"


STATE: dict = {
    "project": None,
    "org": None,
}  # The open project and the selected org level (local, one user).

# The roots of the two sibling repos that the app works with:
# - reference_root: the input repo with the reference ontologies (CCO,
#   BFO and others).
# - internal_root: the output repo where the built ontologies are.
ROOTS: dict = {"reference_root": "", "internal_root": ""}

# Org-level locks to prevent overlapping exports. Maps org name to Lock.
_ORG_LOCKS: dict = {}
# Guards _ORG_LOCKS. Two requests can run in the threadpool at once,
# so the check-then-create must be atomic.
_ORG_LOCKS_LOCK = threading.Lock()


def _get_org_lock(org: str) -> threading.Lock:
    """Get or create a lock for the given org."""
    with _ORG_LOCKS_LOCK:
        if org not in _ORG_LOCKS:
            _ORG_LOCKS[org] = threading.Lock()
        return _ORG_LOCKS[org]


def _roots_from_disk() -> dict:
    try:
        d = json.loads(STATE_FILE.read_text(encoding="utf-8"))
        return {
            "reference_root": d.get("reference_root", "") or "",
            "internal_root": d.get("internal_root", "") or "",
        }
    except (FileNotFoundError, json.JSONDecodeError, KeyError):
        # File missing, corrupt JSON, or missing keys - use defaults.
        return {"reference_root": "", "internal_root": ""}


def _persist_state(pr: "Project | None" = None) -> None:
    """Save the open project and the configured roots."""
    try:
        data = _roots_from_disk()
        data.update(ROOTS)
        if pr:
            data["root"] = str(pr.root)
        STATE_FILE.write_text(
            json.dumps(data, indent=2), encoding="utf-8"
        )
    except (OSError, IOError) as e:
        # File system errors: disk full, permission denied.
        logger.debug("state: could not persist state: %s", e)


# Load the roots when the module is imported.
ROOTS.update(_roots_from_disk())


def _remember(pr: "Project | None") -> None:
    _persist_state(pr)


def _recall() -> "Project | None":
    # Start with a blank session at each launch. The app does not open
    # the last project again. The user opens or creates a project in
    # each session. The saved work stays in the project folder,
    # unchanged.
    return None


def _current() -> "Project | None":
    if STATE["project"] is None:
        pr = _recall()
        if pr:
            STATE["project"] = pr
    return STATE["project"]
