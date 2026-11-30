"""Optional filesystem allowlist for operations that read or write user paths.

Set ``RESOLVE_AI_BRIDGE_ALLOWED_ROOTS`` to one or more directories separated by
``os.pathsep`` (``;`` on Windows, ``:`` elsewhere). When set, every path given
to import_media, append_media, add_image and render_current_timeline must
resolve (symlinks and ``..`` included) inside one of those roots, or the
request is refused before anything is sent to Resolve. When unset, behavior is
unchanged. Standard library only; checked in the MCP process for every
transport.
"""

import os
from pathlib import Path

ENV = "RESOLVE_AI_BRIDGE_ALLOWED_ROOTS"
# operation -> parameter names holding one path or a list of paths
PATH_PARAMS = {
    "import_media": ("paths",),
    "append_media": ("paths",),
    "add_image": ("path",),
    "render_current_timeline": ("output_dir",),
}


class PathNotAllowed(ValueError):
    pass


def _resolved(value):
    return Path(os.path.normcase(str(Path(str(value).strip()).expanduser().resolve())))


def allowed_roots(environ=None):
    raw = (os.environ if environ is None else environ).get(ENV, "")
    return [_resolved(part) for part in raw.split(os.pathsep) if part.strip()]


def check(operation, params, environ=None):
    """Raise PathNotAllowed if a path parameter escapes the configured roots."""
    names = PATH_PARAMS.get(operation)
    roots = allowed_roots(environ)
    if not names or not roots or not isinstance(params, dict):
        return
    for name in names:
        values = params.get(name)
        if values is None or values == "":
            continue
        for value in (values if isinstance(values, (list, tuple)) else [values]):
            if not str(value).strip():
                continue
            path = _resolved(value)
            if not any(path == root or root in path.parents for root in roots):
                raise PathNotAllowed(
                    "%s.%s path is outside %s: %s. Nothing was sent to Resolve."
                    % (operation, name, ENV, value))
