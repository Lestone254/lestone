"""The client portal (/client/) and the public "Start a project" form (/start/)."""
import json
import logging
from functools import wraps

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import views as auth_views
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.http import FileResponse, Http404, HttpResponse, HttpResponseBadRequest
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse, reverse_lazy
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from . import paystack, services
from .forms import (ChangeRequestForm, ClientPasswordResetForm, CommentForm, FileUploadForm, LeadForm, PortalLoginForm, ReviewForm,
                    RevisionForm, SignForm)
from .models import Activity, ChangeRequest, Comment, Invoice, Milestone, Payment, ProjectFile, Review

logger = logging.getLogger(__name__)


def client_ip(request):
    return request.META.get("REMOTE_ADDR") or None


def client_required(view):
    """Signed-in clients only. Staff are pointed to the admin panel instead."""
    @login_required(login_url="portal:login")
    @wraps(view)
    def wrapper(request, *args, **kwargs):
        client = getattr(request.user, "client", None)
        if client is None:
            if request.user.is_staff:
                messages.info(request, "That page is for clients. You manage clients here.")
                return redirect("admin_panel:clients")
            raise PermissionDenied
        request.client = client
        return view(request, *args, **kwargs)
    return wrapper


def visible_projects(client):
    """Everything except proposals you haven't sent yet."""
    return client.projects.exclude(status="proposal", proposal_sent_at=None)


def _project(request, pk):
    return get_object_or_404(visible_projects(request.client), pk=pk)


def _to_project(project, anchor=""):
    return redirect(reverse("portal:project", args=[project.pk]) + (f"#{anchor}" if anchor else ""))


# ---------------------------------------------------------------------------
# Sign-in and invites
# ---------------------------------------------------------------------------

class LoginView(auth_views.LoginView):
    template_name = "clients/login.html"
    authentication_form = PortalLoginForm
    redirect_authenticated_user = True
    next_page = reverse_lazy("portal:dashboard")


class WelcomeView(auth_views.PasswordResetConfirmView):
    """The invite link: the client chooses a password, then signs in."""
    template_name = "clients/welcome.html"
    success_url = reverse_lazy("portal:login")
    post_reset_login = False

    def form_valid(self, form):
        messages.success(self.request, "Your password is set. Sign in with your email and new password.")
        return super().form_valid(form)


class ResetView(auth_views.PasswordResetView):
    template_name = "clients/reset.html"
    form_class = ClientPasswordResetForm
    email_template_name = "clients/email/reset.txt"
    subject_template_name = "clients/email/reset_subject.txt"
    success_url = reverse_lazy("portal:reset_sent")

    def form_valid(self, form):
        form.cleaned_data["email"] = form.cleaned_data["email"].strip().lower()
        return super().form_valid(form)


# ---------------------------------------------------------------------------
# Portal pages
# ---------------------------------------------------------------------------

@client_required
def dashboard(request):
    client = request.client
    projects = visible_projects(client)
    invoices = Invoice.objects.filter(project__client=client)
    context = {
        "projects": projects,
        "to_pay": invoices.filter(status="sent"),
        "to_sign": client.agreements.filter(status="sent"),
        "to_accept": projects.filter(status="proposal"),
        "to_review": Milestone.objects.filter(project__in=projects, status="submitted"),
        "quotes": ChangeRequest.objects.filter(project__in=projects, status="quoted"),
        "activity": Activity.objects.filter(project__in=projects).select_related("actor")[:8],
    }
    return render(request, "clients/dashboard.html", context)


@client_required
def project(request, pk):
    project = _project(request, pk)
    context = {
        "project": project,
        "milestones": project.milestones.prefetch_related("files"),
        "invoices": project.invoices.exclude(status="draft"),
        "agreements": project.agreements.exclude(status="draft"),
        "change_requests": project.change_requests.all(),
        "files": project.files.select_related("uploaded_by", "milestone"),
        "comments": project.comments.select_related("author", "milestone"),
        "activity": project.activity.select_related("actor")[:15],
        "sign_form": SignForm(), "comment_form": CommentForm(), "upload_form": FileUploadForm(),
        "change_form": ChangeRequestForm(), "revision_form": RevisionForm(),
        "review": getattr(project, "review", None),
    }
    return render(request, "clients/project.html", context)


@client_required
@require_POST
def accept_proposal(request, pk):
    project = _project(request, pk)
    if not project.awaiting_acceptance:
        messages.error(request, "This proposal can't be accepted any more.")
        return _to_project(project)
    if project.proposal_valid_until and project.proposal_valid_until < timezone.localdate():
        messages.error(request, "This proposal has expired. Send me a message and I'll refresh it.")
        return _to_project(project)
    form = SignForm(request.POST)
    if not form.is_valid():
        messages.error(request, "To accept, type your full name and tick the box.")
        return _to_project(project, "proposal")
    services.accept_proposal(project, form.cleaned_data["full_name"], client_ip(request), request.user)
    messages.success(request, "Proposal accepted. Thank you! Work starts now.")
    return _to_project(project)


@client_required
@require_POST
def milestone_action(request, pk):
    milestone = get_object_or_404(Milestone, pk=pk, project__in=visible_projects(request.client))
    project = milestone.project
    if milestone.status != "submitted":
        messages.error(request, "This milestone isn't waiting for your sign-off.")
        return _to_project(project, "milestones")
    if request.POST.get("action") == "approve":
        services.approve_milestone(milestone, request.client.name, request.user)
        messages.success(request, f"“{milestone.title}” approved. Thank you!")
    else:
        form = RevisionForm(request.POST)
        if not form.is_valid():
            messages.error(request, "Tell me what should change (at least a few words).")
            return _to_project(project, "milestones")
        services.request_revision(milestone, form.cleaned_data["note"], request.user)
        messages.success(request, "Got it. I'll make the changes and send it back.")
    return _to_project(project, "milestones")


@client_required
@require_POST
def comment(request, pk):
    project = _project(request, pk)
    form = CommentForm(request.POST)
    if form.is_valid():
        milestone = project.milestones.filter(pk=form.cleaned_data["milestone"]).first() if form.cleaned_data["milestone"] else None
        Comment.objects.create(project=project, milestone=milestone, author=request.user, body=form.cleaned_data["body"])
        services.notify_me(f"Message on {project.title}", f"{request.client} wrote:\n\n{form.cleaned_data['body']}",
                           reverse("admin_panel:client_project", args=[project.pk]) + "#discussion",
                           reply_to=[request.client.email])
        messages.success(request, "Message sent.")
    else:
        messages.error(request, "Write a message first.")
    return _to_project(project, "discussion")


@client_required
@require_POST
def upload(request, pk):
    project = _project(request, pk)
    form = FileUploadForm(request.POST, request.FILES)
    if form.is_valid():
        f = form.cleaned_data["file"]
        milestone = project.milestones.filter(pk=form.cleaned_data["milestone"]).first() if form.cleaned_data["milestone"] else None
        ProjectFile.objects.create(project=project, milestone=milestone, file=f, name=f.name[:200], size=f.size,
                                   note=form.cleaned_data["note"], uploaded_by=request.user)
        services.log(project, request.user, f"File “{f.name[:120]}” uploaded")
        services.notify_me(f"New file on {project.title}", f"{request.client} uploaded “{f.name}”.",
                           reverse("admin_panel:client_project", args=[project.pk]) + "#files")
        messages.success(request, f"“{f.name}” uploaded.")
    else:
        messages.error(request, " ".join(e for errs in form.errors.values() for e in errs))
    return _to_project(project, "files")


@login_required(login_url="portal:login")
def download(request, pk):
    """Files are only ever served here: to staff, or to the client the project belongs to."""
    f = get_object_or_404(ProjectFile, pk=pk)
    client = getattr(request.user, "client", None)
    if not request.user.is_staff and (client is None or f.project.client_id != client.pk):
        raise Http404
    try:
        return FileResponse(f.file.open("rb"), as_attachment=True, filename=f.name)
    except FileNotFoundError:
        raise Http404


@client_required
def invoices(request):
    items = Invoice.objects.filter(project__client=request.client).exclude(status="draft").select_related("project")
    return render(request, "clients/invoices.html", {"invoices": items})


@client_required
def invoice(request, pk):
    inv = get_object_or_404(Invoice.objects.exclude(status="draft"), pk=pk, project__client=request.client)
    return render(request, "clients/invoice.html", {
        "invoice": inv, "online": paystack.enabled(),
        "payments": inv.payments.filter(status="success"),
        **services.business_context(),
    })


@client_required
@require_POST
def pay(request, pk):
    inv = get_object_or_404(Invoice, pk=pk, project__client=request.client, status="sent")
    if not paystack.enabled():
        messages.error(request, "Online payment isn't available right now. See the payment instructions below.")
        return redirect("portal:invoice", pk=inv.pk)
    try:
        url = services.start_paystack(inv, request.build_absolute_uri(reverse("portal:paystack_return")))
    except paystack.PaystackError:
        logger.exception("Paystack checkout for %s could not start", inv.number)
        messages.error(request, "The payment page couldn't be opened. Please try again in a moment.")
        return redirect("portal:invoice", pk=inv.pk)
    return redirect(url)


@client_required
def paystack_return(request):
    reference = request.GET.get("reference") or request.GET.get("trxref") or ""
    payment = Payment.objects.filter(reference=reference, invoice__project__client=request.client).first()
    if payment is None:
        raise Http404
    try:
        payment = services.finish_paystack(reference)
    except paystack.PaystackError:
        logger.exception("Paystack verify failed for %s", reference)
        messages.info(request, "We're confirming your payment. This page will show it as paid once Paystack confirms.")
        return redirect("portal:invoice", pk=payment.invoice_id)
    if payment.status == "success":
        messages.success(request, "Payment received. Thank you! A receipt is on its way to your email.")
    else:
        messages.error(request, "The payment didn't go through. You can try again.")
    return redirect("portal:invoice", pk=payment.invoice_id)


@csrf_exempt
@require_POST
def paystack_webhook(request):
    if not paystack.enabled() or not paystack.valid_signature(request.body, request.headers.get("X-Paystack-Signature", "")):
        return HttpResponseBadRequest("bad signature")
    try:
        event = json.loads(request.body)
    except ValueError:
        return HttpResponseBadRequest("bad json")
    if event.get("event") == "charge.success":
        reference = (event.get("data") or {}).get("reference", "")
        try:
            services.finish_paystack(reference)
        except paystack.PaystackError:
            logger.exception("Webhook verify failed for %s", reference)
            return HttpResponse(status=502)  # Paystack retries later
    return HttpResponse("ok")


@client_required
def agreements(request):
    return render(request, "clients/agreements.html",
                  {"agreements": request.client.agreements.exclude(status="draft").select_related("project")})


@client_required
def agreement(request, pk):
    item = get_object_or_404(request.client.agreements.exclude(status="draft"), pk=pk)
    form = SignForm(request.POST or None)
    if request.method == "POST":
        if item.status != "sent":
            messages.error(request, "This agreement can't be signed.")
        elif form.is_valid():
            services.sign_agreement(item, form.cleaned_data["full_name"], client_ip(request),
                                    request.META.get("HTTP_USER_AGENT", ""), request.user)
            messages.success(request, "Signed. A copy has been emailed to you.")
            return redirect("portal:agreement", pk=item.pk)
    return render(request, "clients/agreement.html", {"agreement": item, "form": form})


@client_required
@require_POST
def change_request_new(request, pk):
    project = _project(request, pk)
    form = ChangeRequestForm(request.POST)
    if project.status not in ("active", "on_hold"):
        messages.error(request, "Change requests are for projects in progress.")
    elif form.is_valid():
        cr = form.save(commit=False)
        cr.project, cr.requested_by = project, request.user
        cr.save()
        services.log(project, request.user, f"Change request “{cr.title}” sent")
        services.notify_me(f"Change request: {cr.title}", f"{request.client} asked for a change on "
                           f"“{project.title}”:\n\n{cr.title}\n\n{cr.description}",
                           reverse("admin_panel:client_project", args=[project.pk]) + "#changes")
        messages.success(request, "Change request sent. I'll reply with a quote.")
    else:
        messages.error(request, "Give the change a title and some details.")
    return _to_project(project, "changes")


@client_required
@require_POST
def change_request_decide(request, pk):
    cr = get_object_or_404(ChangeRequest, pk=pk, project__in=visible_projects(request.client))
    action = request.POST.get("action")
    if action == "withdraw" and cr.status in ("requested", "quoted"):
        cr.status, cr.decided_at = "withdrawn", timezone.now()
        cr.save(update_fields=["status", "decided_at"])
        services.log(cr.project, request.user, f"Change request “{cr.title}” withdrawn")
        messages.success(request, "Change request withdrawn.")
    elif action == "decline" and cr.status == "quoted":
        cr.status, cr.decided_at = "declined", timezone.now()
        cr.save(update_fields=["status", "decided_at"])
        services.log(cr.project, request.user, f"Quote for “{cr.title}” declined")
        services.notify_me(f"Quote declined: {cr.title}", f"{request.client} declined the quote for “{cr.title}”.",
                           reverse("admin_panel:client_project", args=[cr.project_id]) + "#changes")
        messages.success(request, "Quote declined.")
    elif action == "approve" and cr.status == "quoted":
        form = SignForm(request.POST)
        if not form.is_valid():
            messages.error(request, "To approve, type your full name and tick the box.")
        else:
            agreement = services.approve_change_request(cr, form.cleaned_data["full_name"], client_ip(request),
                                                        request.META.get("HTTP_USER_AGENT", ""), request.user)
            messages.success(request, "Approved. The extension is signed and a copy is in your email.")
            return redirect("portal:agreement", pk=agreement.pk)
    else:
        messages.error(request, "That can't be done to this change request.")
    return _to_project(cr.project, "changes")


@client_required
def review(request, pk):
    project = _project(request, pk)
    if project.status != "completed":
        messages.info(request, "You can leave a review once the project is complete.")
        return _to_project(project)
    existing = Review.objects.filter(project=project).first()
    if existing:
        messages.info(request, "Thanks — you've already reviewed this project.")
        return _to_project(project)
    form = ReviewForm(request.POST or None, initial={
        "display_name": request.client.name,
        "role": request.client.company,
    })
    if request.method == "POST" and form.is_valid():
        r = form.save(commit=False)
        r.client, r.project = request.client, project
        r.save()
        services.log(project, request.user, f"Review left ({r.rating}/5)")
        services.notify_me(f"New review: {r.rating}/5 from {r.display_name}",
                           f"{r.title}\n\n{r.body}\n\nPublishing allowed: {'yes' if r.allow_publish else 'no'}",
                           reverse("admin_panel:reviews"))
        messages.success(request, "Thank you for the review!")
        return _to_project(project)
    return render(request, "clients/review.html", {"project": project, "form": form})


# ---------------------------------------------------------------------------
# Public intake form
# ---------------------------------------------------------------------------

def start_project(request):
    form = LeadForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        if not form.is_spam():
            lead = form.save()
            services.notify_me(
                f"New project enquiry from {lead.name}",
                f"{lead.name} <{lead.email}> {lead.phone}\nCompany: {lead.company or '—'}\n"
                f"Service: {lead.get_service_display()}\nBudget: {lead.get_budget_display()}\n"
                f"Timeline: {lead.get_timeline_display()}\n\n{lead.brief}",
                reverse("admin_panel:leads"), reply_to=[lead.email])
            services.send_mail(
                f"Thanks for your enquiry — {settings.BUSINESS_NAME}",
                f"Hi {lead.name},\n\nThanks for telling me about your project. I read every enquiry myself and "
                "will reply within two working days with next steps.\n\nHere's what you sent:\n\n"
                f"{lead.brief}\n\n— {settings.BUSINESS_NAME}\n{settings.SITE_URL}",
                [lead.email])
        return redirect("start_project_thanks")
    return render(request, "clients/start.html", {"form": form})


def start_project_thanks(request):
    return render(request, "clients/start_thanks.html")
