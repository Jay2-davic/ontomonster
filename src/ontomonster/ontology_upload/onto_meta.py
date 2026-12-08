"""Sources.yaml metadata helpers.

Holds the helpers that read the sources.yaml of the reference root.
_load_sources_yaml reads the reference root from the module-level
ROOTS dict in ontomonster.api.state.
"""

import logging
from pathlib import Path

from ontomonster.api.state import ROOTS

logger = logging.getLogger("onto_monster")


def _load_sources_yaml() -> dict | None:
    """Return the sources.yaml data, or None if it has no entries.

    Only the external sources.yaml of ROOTS["reference_root"] is read.
    The app ships no bundled ontologies. A missing or unreadable file
    adds nothing.
    """
    paths = []
    rr = ROOTS.get("reference_root", "")
    if rr:
        paths.append(Path(rr) / "sources.yaml")
    merged = []
    seen = set()
    for p in paths:
        if not p.is_file():
            continue
        try:
            import yaml as _yaml
            data = _yaml.safe_load(p.read_text(encoding="utf-8"))
        except Exception as e:  # noqa: BLE001
            # Broad handler: any YAML or I/O error must not stop the
            # app. The bad file is skipped instead.
            logger.debug("sources.yaml: could not read %s: %s", p, e)
            continue
        if not isinstance(data, dict):
            continue
        for o in data.get("ontologies") or []:
            if not isinstance(o, dict):
                continue
            name = o.get("filename")
            if name:
                if name in seen:
                    continue
                seen.add(name)
            merged.append(o)
    if not merged:
        return None
    return {"ontologies": merged}
