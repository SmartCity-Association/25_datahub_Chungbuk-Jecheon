from .config import PUBLIC_BASE_URL


def route_path(request):
    """ASGI supports both stripped proxy paths and paths containing root_path."""
    path = request.scope["path"]
    prefix = request.scope.get("root_path", "").rstrip("/")
    if prefix and (path == prefix or path.startswith(prefix + "/")):
        return path[len(prefix):] or "/"
    return path


def public_url(request, path):
    """Use a configured public origin/prefix; do not trust arbitrary prefix headers."""
    base = PUBLIC_BASE_URL or str(request.base_url).rstrip("/")
    return base + "/" + path.lstrip("/")
