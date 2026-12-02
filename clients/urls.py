from django.contrib.auth import views as auth_views
from django.urls import path, reverse_lazy

from . import views

app_name = "portal"

urlpatterns = [
    path("", views.dashboard, name="dashboard"),
    path("projects/<int:pk>/", views.project, name="project"),
    path("projects/<int:pk>/accept/", views.accept_proposal, name="accept_proposal"),
    path("projects/<int:pk>/comment/", views.comment, name="comment"),
    path("projects/<int:pk>/upload/", views.upload, name="upload"),
    path("projects/<int:pk>/changes/", views.change_request_new, name="change_request_new"),
    path("projects/<int:pk>/review/", views.review, name="review"),
    path("milestones/<int:pk>/", views.milestone_action, name="milestone_action"),
    path("changes/<int:pk>/", views.change_request_decide, name="change_request_decide"),
    path("files/<int:pk>/", views.download, name="download"),
    path("invoices/", views.invoices, name="invoices"),
    path("invoices/<int:pk>/", views.invoice, name="invoice"),
    path("invoices/<int:pk>/pay/", views.pay, name="pay"),
    path("paystack/return/", views.paystack_return, name="paystack_return"),
    path("paystack/webhook/", views.paystack_webhook, name="paystack_webhook"),
    path("agreements/", views.agreements, name="agreements"),
    path("agreements/<int:pk>/", views.agreement, name="agreement"),

    # Sign-in
    path("login/", views.LoginView.as_view(), name="login"),
    path("logout/", auth_views.LogoutView.as_view(next_page=reverse_lazy("portal:login")), name="logout"),
    path("welcome/<uidb64>/<token>/", views.WelcomeView.as_view(), name="welcome"),
    path("password/reset/", views.ResetView.as_view(), name="reset"),
    path("password/reset/sent/", auth_views.PasswordResetDoneView.as_view(
        template_name="clients/reset_sent.html"), name="reset_sent"),
    path("password/", auth_views.PasswordChangeView.as_view(
        template_name="clients/password.html", success_url=reverse_lazy("portal:dashboard")), name="password"),
]
