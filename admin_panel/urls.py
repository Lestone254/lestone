from django.contrib.auth import views as auth_views
from django.urls import path, reverse_lazy

from . import views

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

    # Account
    path("login/", auth_views.LoginView.as_view(
        template_name="admin_panel/login.html", redirect_authenticated_user=True,
        next_page=reverse_lazy("admin_panel:dashboard")), name="login"),
    path("logout/", auth_views.LogoutView.as_view(next_page=reverse_lazy("admin_panel:login")), name="logout"),
    path("password/", auth_views.PasswordChangeView.as_view(
        template_name="admin_panel/password.html",
        success_url=reverse_lazy("admin_panel:dashboard")), name="password_change"),
]
