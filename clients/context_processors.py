def portal(request):
    """The signed-in client, for the portal's header (portal pages only)."""
    if not request.path.startswith("/client/") or not getattr(request, "user", None) or not request.user.is_authenticated:
        return {}
    return {"portal_client": getattr(request.user, "client", None)}
