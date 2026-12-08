"""Project management: model, I/O, workspaces, export."""

from ontomonster.project.model import (
    Project,
    ProjectError,
    slugify,
    default_namespace,
    normalize_namespace,
)
from ontomonster.project.io import (
    load_project,
    build_graph,
    import_project_from_text,
    project_to_turtle,
)
from ontomonster.project.parquet import (
    save_version,
    load_version,
    list_versions,
)
from ontomonster.project.linkml import (
    validate_schema_text,
    schema_text_to_project,
)

__all__ = [
    "Project", "ProjectError", "slugify",
    "default_namespace", "normalize_namespace",
    "load_project", "build_graph",
    "import_project_from_text", "project_to_turtle",
    "save_version", "load_version", "list_versions",
    "validate_schema_text", "schema_text_to_project",
]
