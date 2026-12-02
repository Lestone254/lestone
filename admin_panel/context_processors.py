CLIENT_PAGES = ("clients", "client_create", "client_detail", "client_edit", "client_project",
                "client_project_create", "client_project_edit")


def panel(request):
    """Sidebar counts shown in the admin panel (staff pages only)."""
    if not request.path.startswith("/admin-panel/") or not getattr(request, "user", None) or not request.user.is_staff:
        return {}
    from clients.models import ChangeRequest, Lead, Milestone, Review
    from core.models import ContactMessage

    from .models import TwoFactor
    return {
        "panel_new_messages": ContactMessage.objects.filter(handled=False).count(),
        "panel_new_leads": Lead.objects.filter(status="new").count(),
        "panel_client_todo": ChangeRequest.objects.filter(status="requested").count()
        + Milestone.objects.filter(status="revision").count(),
        "panel_new_reviews": Review.objects.filter(is_approved=False, allow_publish=True).count(),
        "panel_client_pages": CLIENT_PAGES,
        "panel_2fa_off": not TwoFactor.objects.filter(user=request.user).exists(),
    }
