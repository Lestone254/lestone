"""Admin panel sign-in with an optional authenticator-app step, and the Security page."""
import time

from django.contrib import messages
from django.contrib.auth import get_user_model, login
from django.contrib.auth import views as auth_views
from django.shortcuts import redirect, render
from django.urls import reverse_lazy

from . import security
from .forms import StaffLoginForm
from .models import LoginAttempt, TwoFactor
from .views import staff_required

User = get_user_model()

PENDING = "2fa_pending"  # session key: password checked, code still to come
PENDING_MAX_AGE = 5 * 60
SETUP = "2fa_setup"  # session key: secret shown on the Security page, not yet confirmed


class StaffLoginView(auth_views.LoginView):
    template_name = "admin_panel/login.html"
    authentication_form = StaffLoginForm
    redirect_authenticated_user = True
    next_page = reverse_lazy("admin_panel:dashboard")

    def dispatch(self, request, *args, **kwargs):
        # Someone signed in to the client portal still gets the form, not a 403.
        self.redirect_authenticated_user = request.user.is_staff
        return super().dispatch(request, *args, **kwargs)

    def form_valid(self, form):
        user = form.get_user()
        if not TwoFactor.objects.filter(user=user).exists():
            return super().form_valid(form)
        # Right password; sign in only once the code checks out too.
        self.request.session[PENDING] = {"user": user.pk, "backend": user.backend,
                                         "next": self.get_success_url(), "at": time.time()}
        return redirect("admin_panel:login_verify")


def login_verify(request):
    pending = request.session.get(PENDING)
    user = None
    if pending and time.time() - pending["at"] < PENDING_MAX_AGE:
        user = User.objects.filter(pk=pending["user"], is_active=True, is_staff=True).first()
    device = TwoFactor.objects.filter(user=user).first() if user else None
    if not device:
        request.session.pop(PENDING, None)
        messages.error(request, "Your sign-in timed out. Please sign in again.")
        return redirect("admin_panel:login")

    error = None
    if request.method == "POST":
        username = user.get_username()
        if security.locked_out(request, username):
            request.session.pop(PENDING, None)
            messages.error(request, security.LOCKED_MESSAGE)
            return redirect("admin_panel:login")
        if security.check_code(device, request.POST.get("code")):
            request.session.pop(PENDING, None)
            login(request, user, backend=pending["backend"])
            if not device.recovery_codes:
                messages.warning(request, "You've used your last recovery code. Make new ones on the Security page.")
            return redirect(pending["next"])
        security.record(request, username, False, step="code")
        error = "That code isn't right. Use the newest one; they change every 30 seconds."
    return render(request, "admin_panel/login_verify.html", {"error": error})


@staff_required
def security_settings(request):
    device = TwoFactor.objects.filter(user=request.user).first()
    new_codes = None

    if request.method == "POST":
        action, code = request.POST.get("action"), request.POST.get("code", "")
        if action == "enable" and not device:
            secret = request.session.get(SETUP)
            step = security.matching_step(secret, code) if secret else None
            if step:
                device = TwoFactor.objects.create(user=request.user, secret=secret, last_step=step)
                new_codes = security.new_recovery_codes(device)
                request.session.pop(SETUP, None)
                messages.success(request, "Two-factor sign-in is on. Save your recovery codes now.")
            else:
                messages.error(request, "That code didn't match. Type the newest code from the app.")
        elif action in ("disable", "new_codes") and device:
            if not security.check_code(device, code):
                messages.error(request, "That code isn't right.")
            elif action == "disable":
                device.delete()
                messages.success(request, "Two-factor sign-in is off. Your password alone now signs you in.")
                return redirect("admin_panel:security")
            else:
                new_codes = security.new_recovery_codes(device)
                messages.success(request, "New recovery codes made; the old ones no longer work.")
        if new_codes is None:
            return redirect("admin_panel:security")

    ctx = {"device": device, "new_codes": new_codes,
           "attempts": LoginAttempt.objects.filter(username=request.user.get_username().lower())[:15]}
    if not device:
        secret = request.session.get(SETUP) or security.new_secret()
        request.session[SETUP] = secret
        uri = security.setup_uri(secret, request.user.get_username())
        ctx.update(secret=" ".join(secret[i:i + 4] for i in range(0, len(secret), 4)),
                   qr=security.qr_svg(uri), uri=uri)
    return render(request, "admin_panel/security.html", ctx)
