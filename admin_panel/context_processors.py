def panel(request):
    """The unread-message count shown in the panel's sidebar (staff pages only)."""
    if not request.path.startswith("/admin-panel/") or not getattr(request, "user", None) or not request.user.is_staff:
        return {}
    from core.models import ContactMessage
    return {"panel_new_messages": ContactMessage.objects.filter(handled=False).count()}
