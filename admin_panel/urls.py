from django.contrib.auth import views as auth_views
from django.urls import path, reverse_lazy

from . import views, views_clients as vc, views_security as vs

app_name = "admin_panel"

urlpatterns = [
    path("", views.dashboard, name="dashboard"),

    # Blog
    path("posts/", views.posts, name="posts"),
    path("posts/new/", views.post_edit, name="post_create"),
    path("posts/<int:pk>/", views.post_edit, name="post_edit"),
    path("posts/<int:pk>/action/", views.post_action, name="post_action"),
    path("posts/preview/", views.markdown_preview, name="markdown_preview"),

    # Projects
    path("projects/", views.projects, name="projects"),
    path("projects/new/", views.project_edit, name="project_create"),
    path("projects/<int:pk>/", views.project_edit, name="project_edit"),
    path("projects/<int:pk>/action/", views.project_action, name="project_action"),

    # Messages
    path("messages/", views.inbox, name="messages"),
    path("messages/<int:pk>/action/", views.message_action, name="message_action"),

    # Profile
    path("profile/", views.profile, name="profile"),
    path("profile/education/new/", views.education_edit, name="education_create"),
    path("profile/education/<int:pk>/", views.education_edit, name="education_edit"),

    # Clients
    path("leads/", vc.leads, name="leads"),
    path("leads/<int:pk>/action/", vc.lead_action, name="lead_action"),
    path("clients/", vc.clients, name="clients"),
    path("clients/new/", vc.client_edit, name="client_create"),
    path("clients/<int:pk>/", vc.client_detail, name="client_detail"),
    path("clients/<int:pk>/edit/", vc.client_edit, name="client_edit"),
    path("clients/<int:pk>/action/", vc.client_action, name="client_action"),
    path("clients/<int:client_pk>/projects/new/", vc.client_project_edit, name="client_project_create"),
    path("clients/<int:client_pk>/agreements/new/", vc.agreement_edit, name="agreement_create"),
    path("client-projects/<int:pk>/", vc.client_project, name="client_project"),
    path("client-projects/<int:pk>/edit/", vc.client_project_edit, name="client_project_edit"),
    path("client-projects/<int:pk>/action/", vc.client_project_action, name="client_project_action"),
    path("client-projects/<int:project_pk>/invoices/new/", vc.invoice_edit, name="invoice_create"),
    path("milestones/<int:pk>/action/", vc.milestone_action, name="milestone_action"),
    path("change-requests/<int:pk>/action/", vc.change_request_action, name="change_request_action"),
    path("invoices/", vc.invoices, name="invoices"),
    path("invoices/<int:pk>/", vc.invoice_edit, name="invoice_edit"),
    path("invoices/<int:pk>/view/", vc.invoice_view, name="invoice_view"),
    path("invoices/<int:pk>/action/", vc.invoice_action, name="invoice_action"),
    path("agreements/", vc.agreements, name="agreements"),
    path("agreements/<int:pk>/", vc.agreement_edit, name="agreement_edit"),
    path("agreements/<int:pk>/action/", vc.agreement_action, name="agreement_action"),
    path("agreements/templates/new/", vc.agreement_template_edit, name="agreement_template_create"),
    path("agreements/templates/<int:pk>/", vc.agreement_template_edit, name="agreement_template_edit"),
    path("reviews/", vc.reviews, name="reviews"),
    path("reviews/<int:pk>/action/", vc.review_action, name="review_action"),

    # Account
    path("login/", vs.StaffLoginView.as_view(), name="login"),
    path("login/verify/", vs.login_verify, name="login_verify"),
    path("security/", vs.security_settings, name="security"),
    path("logout/", auth_views.LogoutView.as_view(next_page=reverse_lazy("admin_panel:login")), name="logout"),
    path("password/", auth_views.PasswordChangeView.as_view(
        template_name="admin_panel/password.html",
        success_url=reverse_lazy("admin_panel:dashboard")), name="password_change"),
]
