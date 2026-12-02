"""Admin panel pages for clients: leads, clients, projects, invoices, agreements and reviews."""
from datetime import timedelta

from django.contrib import messages
from django.core.paginator import Paginator
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from clients import paystack, services
from clients.forms import (AgreementForm, AgreementTemplateForm, ClientForm, ClientProjectForm, CommentForm,
                           FileUploadForm, InvoiceForm, ManualPaymentForm, MilestoneFormSet, QuoteForm)
from clients.models import (Agreement, AgreementTemplate, ChangeRequest, Client, ClientProject, Comment, Invoice,
                            Lead, Milestone, ProjectFile, Review)

from .views import _back, staff_required


def _to_project(project, anchor=""):
    return redirect(reverse("admin_panel:client_project", args=[project.pk]) + (f"#{anchor}" if anchor else ""))


# ---------------------------------------------------------------------------
# Leads
# ---------------------------------------------------------------------------

@staff_required
def leads(request):
    show = request.GET.get("show", "new")
    statuses = dict(Lead.STATUS_CHOICES)
    if show not in statuses and show != "all":
        show = "new"
    qs = Lead.objects.all() if show == "all" else Lead.objects.filter(status=show)
    counts = dict(Lead.objects.values_list("status").annotate(n=Count("pk")))
    tabs = [(k, v, counts.get(k, 0)) for k, v in statuses.items()] + [("all", "All", Lead.objects.count())]
    opened = Lead.objects.filter(pk=request.GET.get("open")).first() if request.GET.get("open", "").isdigit() else None
    page = Paginator(qs, 25).get_page(request.GET.get("page"))
    return render(request, "admin_panel/clients/leads.html",
                  {"page": page, "show": show, "tabs": tabs, "opened": opened, "statuses": Lead.STATUS_CHOICES})


@staff_required
@require_POST
def lead_action(request, pk):
    lead = get_object_or_404(Lead, pk=pk)
    action = request.POST.get("action")
    if action == "convert":
        client = Client.objects.filter(email__iexact=lead.email).first()
        if client is None:
            client = Client.objects.create(name=lead.name, email=lead.email.lower(), company=lead.company,
                                           phone=lead.phone, notes=f"From enquiry on {lead.created_at:%d %b %Y}:\n{lead.brief}")
        lead.client, lead.status = client, "converted"
        lead.save(update_fields=["client", "status"])
        messages.success(request, f"{client.name} is now a client. Invite them to the portal when you're ready.")
        return redirect("admin_panel:client_detail", pk=client.pk)
    if action == "delete":
        lead.delete()
        messages.success(request, "Enquiry deleted.")
        return redirect("admin_panel:leads")
    if action in dict(Lead.STATUS_CHOICES):
        lead.status = action
        lead.save(update_fields=["status"])
    return redirect(_back(request, "admin_panel:leads"))


# ---------------------------------------------------------------------------
# Clients
# ---------------------------------------------------------------------------

@staff_required
def clients(request):
    q = request.GET.get("q", "").strip()
    qs = Client.objects.annotate(n_projects=Count("projects", distinct=True)).select_related("user").order_by("name")
    if q:
        qs = qs.filter(Q(name__icontains=q) | Q(email__icontains=q) | Q(company__icontains=q))
    page = Paginator(qs, 25).get_page(request.GET.get("page"))
    return render(request, "admin_panel/clients/clients.html", {"page": page, "q": q})


@staff_required
def client_edit(request, pk=None):
    client = get_object_or_404(Client, pk=pk) if pk else None
    form = ClientForm(request.POST or None, instance=client, initial={"send_invite": client is None})
    if request.method == "POST" and form.is_valid():
        client = form.save()
        if form.cleaned_data.get("send_invite"):
            _invite(request, client)
        messages.success(request, f"Saved {client.name}.")
        return redirect("admin_panel:client_detail", pk=client.pk)
    return render(request, "admin_panel/clients/client_form.html", {"form": form, "client": client})


def _invite(request, client):
    try:
        sent = services.send_invite(client)
    except ValueError as exc:
        messages.error(request, str(exc))
        return
    if sent:
        messages.success(request, f"Invite emailed to {client.email}.")
    else:
        messages.error(request, "The invite email couldn't be sent. Try again in a moment.")


@staff_required
def client_detail(request, pk):
    client = get_object_or_404(Client.objects.select_related("user"), pk=pk)
    return render(request, "admin_panel/clients/client_detail.html", {
        "client": client,
        "projects": client.projects.all(),
        "agreements": client.agreements.select_related("project"),
        "invoices": Invoice.objects.filter(project__client=client).select_related("project"),
        "reviews": client.reviews.all(),
        "leads": client.leads.all(),
    })


@staff_required
@require_POST
def client_action(request, pk):
    client = get_object_or_404(Client, pk=pk)
    action = request.POST.get("action")
    if action == "invite":
        _invite(request, client)
    elif action == "disable" and client.user:
        client.user.is_active = not client.user.is_active
        client.user.save(update_fields=["is_active"])
        messages.success(request, "Portal access " + ("restored." if client.user.is_active else "turned off."))
    elif action == "delete":
        user = client.user
        client.delete()
        if user and not user.is_staff:
            user.delete()
        messages.success(request, "Client deleted with their projects, invoices and agreements.")
        return redirect("admin_panel:clients")
    return redirect("admin_panel:client_detail", pk=client.pk)


# ---------------------------------------------------------------------------
# Client projects
# ---------------------------------------------------------------------------

@staff_required
def client_project_edit(request, client_pk=None, pk=None):
    project = get_object_or_404(ClientProject, pk=pk) if pk else None
    client = project.client if project else get_object_or_404(Client, pk=client_pk)
    form = ClientProjectForm(request.POST or None, instance=project)
    formset = MilestoneFormSet(request.POST or None, instance=project or ClientProject(client=client), prefix="m")
    if request.method == "POST" and form.is_valid() and formset.is_valid():
        project = form.save(commit=False)
        project.client = client
        project.save()
        formset.instance = project
        formset.save()
        services.log(project, request.user, "Project details updated" if pk else "Project created")
        messages.success(request, f"Saved “{project.title}”.")
        return _to_project(project)
    return render(request, "admin_panel/clients/project_form.html",
                  {"form": form, "formset": formset, "project": project, "client": client})


@staff_required
def client_project(request, pk):
    project = get_object_or_404(ClientProject.objects.select_related("client"), pk=pk)
    return render(request, "admin_panel/clients/project.html", {
        "project": project,
        "client": project.client,
        "milestones": project.milestones.all(),
        "invoices": project.invoices.select_related("milestone"),
        "agreements": project.agreements.all(),
        "change_requests": project.change_requests.all(),
        "files": project.files.select_related("uploaded_by", "milestone"),
        "comments": project.comments.select_related("author", "milestone"),
        "activity": project.activity.select_related("actor")[:30],
        "statuses": ClientProject.STATUS_CHOICES,
        "comment_form": CommentForm(), "upload_form": FileUploadForm(), "quote_form": QuoteForm(),
        "payment_form": ManualPaymentForm(), "online": paystack.enabled(),
    })


@staff_required
@require_POST
def client_project_action(request, pk):
    project = get_object_or_404(ClientProject, pk=pk)
    action = request.POST.get("action")
    if action == "send_proposal":
        if not project.milestones.exists():
            messages.error(request, "Add at least one milestone before sending the proposal.")
        elif not project.client.user:
            messages.error(request, "Invite the client to the portal first, so they can open the proposal.")
        else:
            services.send_proposal(project, request.user)
            messages.success(request, "Proposal sent.")
    elif action == "status":
        new = request.POST.get("status")
        if new in dict(ClientProject.STATUS_CHOICES) and new != project.status:
            project.status = new
            project.save(update_fields=["status"])
            services.log(project, request.user, f"Status changed to {project.get_status_display()}")
            if new == "completed":
                services.notify_client(project.client, f"Project complete: {project.title}",
                                       f"“{project.title}” is complete — thank you for working with me! If you have two "
                                       "minutes, I'd be grateful for a short review.",
                                       reverse("portal:review", args=[project.pk]))
            messages.success(request, f"Status is now {project.get_status_display()}.")
    elif action == "comment":
        form = CommentForm(request.POST)
        if form.is_valid():
            Comment.objects.create(project=project, author=request.user, body=form.cleaned_data["body"])
            services.notify_client(project.client, f"New message on {project.title}", form.cleaned_data["body"],
                                   reverse("portal:project", args=[project.pk]) + "#discussion")
            messages.success(request, "Message sent to the client.")
        return _to_project(project, "discussion")
    elif action == "upload":
        form = FileUploadForm(request.POST, request.FILES)
        if form.is_valid():
            f = form.cleaned_data["file"]
            milestone = project.milestones.filter(pk=form.cleaned_data["milestone"]).first() if form.cleaned_data["milestone"] else None
            ProjectFile.objects.create(project=project, milestone=milestone, file=f, name=f.name[:200], size=f.size,
                                       note=form.cleaned_data["note"], uploaded_by=request.user)
            services.log(project, request.user, f"File “{f.name[:120]}” shared")
            services.notify_client(project.client, f"New file on {project.title}", f"I've shared “{f.name}” with you.",
                                   reverse("portal:project", args=[project.pk]) + "#files")
            messages.success(request, f"“{f.name}” shared with the client.")
        else:
            messages.error(request, " ".join(e for errs in form.errors.values() for e in errs))
        return _to_project(project, "files")
    elif action == "delete_file":
        f = get_object_or_404(ProjectFile, pk=request.POST.get("file"), project=project)
        f.file.delete(save=False)
        f.delete()
        messages.success(request, "File deleted.")
        return _to_project(project, "files")
    elif action == "delete":
        project.delete()
        messages.success(request, "Project deleted.")
        return redirect("admin_panel:client_detail", pk=project.client_id)
    return _to_project(project)


@staff_required
@require_POST
def milestone_action(request, pk):
    m = get_object_or_404(Milestone, pk=pk)
    action = request.POST.get("action")
    if action == "start":
        m.status = "in_progress"
        m.save(update_fields=["status"])
        services.log(m.project, request.user, f"Work started on “{m.title}”")
    elif action == "submit":
        services.submit_milestone(m, request.user)
        messages.success(request, "Sent to the client for sign-off.")
    elif action == "reopen":
        m.status, m.approved_at = "in_progress", None
        m.save(update_fields=["status", "approved_at"])
        services.log(m.project, request.user, f"Milestone “{m.title}” reopened")
    elif action == "invoice":
        inv = Invoice.objects.create(project=m.project, milestone=m, title=m.title, amount=m.amount,
                                     currency=m.project.currency, due_date=timezone.localdate() + timedelta(days=7))
        messages.success(request, f"Draft invoice {inv.number} created. Check it, then send it.")
        return redirect("admin_panel:invoice_edit", pk=inv.pk)
    return _to_project(m.project, "milestones")


@staff_required
@require_POST
def change_request_action(request, pk):
    cr = get_object_or_404(ChangeRequest, pk=pk)
    if request.POST.get("action") == "quote" and cr.status in ("requested", "quoted"):
        form = QuoteForm(request.POST)
        if form.is_valid():
            services.quote_change_request(cr, form.cleaned_data["amount"], form.cleaned_data["extra_days"],
                                          form.cleaned_data["note"], request.user)
            messages.success(request, "Quote sent to the client.")
        else:
            messages.error(request, "Enter an amount (0 is fine) and the number of extra days.")
    elif request.POST.get("action") == "decline" and cr.status in ("requested", "quoted"):
        cr.status, cr.decided_at = "declined", timezone.now()
        cr.save(update_fields=["status", "decided_at"])
        services.log(cr.project, request.user, f"Change request “{cr.title}” declined")
        services.notify_client(cr.project.client, f"Change request: {cr.title}",
                               f"I'm not able to take on “{cr.title}” as part of this project. Let's talk about it in the project discussion.",
                               reverse("portal:project", args=[cr.project_id]) + "#changes")
    return _to_project(cr.project, "changes")


# ---------------------------------------------------------------------------
# Invoices
# ---------------------------------------------------------------------------

@staff_required
def invoices(request):
    show = request.GET.get("show", "open")
    filters = {
        "open": Q(status="sent"),
        "overdue": Q(status="sent", due_date__lt=timezone.localdate()),
        "draft": Q(status="draft"),
        "paid": Q(status="paid"),
        "all": Q(),
    }
    if show not in filters:
        show = "open"
    labels = {"open": "Awaiting payment", "overdue": "Overdue", "draft": "Drafts", "paid": "Paid", "all": "All"}
    tabs = [(k, labels[k], Invoice.objects.filter(f).count()) for k, f in filters.items()]
    qs = Invoice.objects.filter(filters[show]).select_related("project__client")
    page = Paginator(qs, 25).get_page(request.GET.get("page"))
    return render(request, "admin_panel/clients/invoices.html", {"page": page, "show": show, "tabs": tabs})


@staff_required
def invoice_edit(request, pk=None, project_pk=None):
    inv = get_object_or_404(Invoice, pk=pk) if pk else None
    project = inv.project if inv else get_object_or_404(ClientProject, pk=project_pk)
    if inv and inv.status not in ("draft", "sent"):
        messages.info(request, "Paid and cancelled invoices can't be changed.")
        return _to_project(project, "invoices")
    form = InvoiceForm(request.POST or None, instance=inv, project=project,
                       initial={"currency": project.currency, "due_date": timezone.localdate() + timedelta(days=7)})
    if request.method == "POST" and form.is_valid():
        inv = form.save(commit=False)
        inv.project = project
        inv.save()
        if "send" in request.POST and inv.status == "draft":
            services.send_invoice(inv, request.user)
            messages.success(request, f"Invoice {inv.number} sent to {project.client.email}.")
        else:
            messages.success(request, f"Saved invoice {inv.number}.")
        return _to_project(project, "invoices")
    return render(request, "admin_panel/clients/invoice_form.html", {"form": form, "invoice": inv, "project": project})


@staff_required
@require_POST
def invoice_action(request, pk):
    inv = get_object_or_404(Invoice, pk=pk)
    action = request.POST.get("action")
    if action == "send" and inv.status == "draft":
        services.send_invoice(inv, request.user)
        messages.success(request, f"Invoice {inv.number} sent.")
    elif action == "remind" and inv.status == "sent":
        services.notify_client(inv.client, f"Reminder: invoice {inv.number}",
                               f"A friendly reminder that invoice {inv.number} ({inv.currency} {inv.amount:,.2f}) is awaiting payment.",
                               reverse("portal:invoice", args=[inv.pk]))
        services.log(inv.project, request.user, f"Payment reminder sent for {inv.number}")
        messages.success(request, "Reminder sent.")
    elif action == "paid" and inv.status in ("draft", "sent"):
        form = ManualPaymentForm(request.POST)
        if form.is_valid():
            services.record_manual_payment(inv, form.cleaned_data["method"], form.cleaned_data["reference"], request.user)
            messages.success(request, f"{inv.number} marked as paid. The client got a receipt.")
        else:
            messages.error(request, " ".join(e for errs in form.errors.values() for e in errs))
    elif action == "cancel" and inv.status in ("draft", "sent"):
        inv.status = "cancelled"
        inv.save(update_fields=["status"])
        services.log(inv.project, request.user, f"Invoice {inv.number} cancelled")
        messages.success(request, f"{inv.number} cancelled.")
    return redirect(_back(request, reverse("admin_panel:client_project", args=[inv.project_id]) + "#invoices"))


@staff_required
def invoice_view(request, pk):
    inv = get_object_or_404(Invoice.objects.select_related("project__client"), pk=pk)
    return render(request, "clients/invoice_print.html", {"invoice": inv, "payments": inv.payments.filter(status="success"),
                                                           **services.business_context()})


# ---------------------------------------------------------------------------
# Agreements
# ---------------------------------------------------------------------------

@staff_required
def agreements(request):
    show = request.GET.get("show", "sent")
    statuses = dict(Agreement.STATUS_CHOICES)
    if show not in statuses and show != "all":
        show = "sent"
    qs = Agreement.objects.all() if show == "all" else Agreement.objects.filter(status=show)
    counts = dict(Agreement.objects.values_list("status").annotate(n=Count("pk")))
    tabs = [(k, v, counts.get(k, 0)) for k, v in statuses.items()] + [("all", "All", Agreement.objects.count())]
    page = Paginator(qs.select_related("client", "project"), 25).get_page(request.GET.get("page"))
    return render(request, "admin_panel/clients/agreements.html",
                  {"page": page, "show": show, "tabs": tabs, "templates": AgreementTemplate.objects.all()})


@staff_required
def agreement_edit(request, pk=None, client_pk=None):
    item = get_object_or_404(Agreement, pk=pk) if pk else None
    client = item.client if item else get_object_or_404(Client, pk=client_pk)
    if item and not item.editable:
        return render(request, "admin_panel/clients/agreement_view.html", {"agreement": item})
    initial = {}
    if not item and request.GET.get("project"):
        initial["project"] = request.GET["project"]
    form = AgreementForm(request.POST or None, instance=item, client=client, initial=initial)
    if request.method == "POST" and form.is_valid():
        item = form.save(commit=False)
        item.client = client
        template = form.cleaned_data.get("template")
        if template and (not item.body.strip() or "use_template" in request.POST):
            item.body = services.fill_placeholders(template.body, client, item.project)
            item.kind = template.kind
            if not item.title:
                item.title = template.name
        item.save()
        if "use_template" in request.POST:
            messages.success(request, "Template filled in. Check the wording, then save or send.")
            return redirect("admin_panel:agreement_edit", pk=item.pk)
        if "send" in request.POST:
            if not client.user:
                messages.error(request, "Saved, but invite the client to the portal before sending it.")
            else:
                services.send_agreement(item, request.user)
                messages.success(request, f"“{item.title}” sent to {client.email} for signature.")
            return redirect("admin_panel:client_detail", pk=client.pk)
        messages.success(request, "Draft saved.")
        return redirect("admin_panel:agreement_edit", pk=item.pk)
    return render(request, "admin_panel/clients/agreement_form.html", {"form": form, "agreement": item, "client": client})


@staff_required
@require_POST
def agreement_action(request, pk):
    item = get_object_or_404(Agreement, pk=pk)
    action = request.POST.get("action")
    if action == "void" and item.status in ("draft", "sent"):
        item.status = "void"
        item.save(update_fields=["status"])
        if item.project:
            services.log(item.project, request.user, f"Agreement “{item.title}” cancelled")
        messages.success(request, "Agreement cancelled.")
    elif action == "remind" and item.status == "sent":
        services.notify_client(item.client, f"Reminder: please sign {item.title}",
                               f"“{item.title}” is still waiting for your signature.",
                               reverse("portal:agreement", args=[item.pk]))
        messages.success(request, "Reminder sent.")
    elif action == "delete" and item.status in ("draft", "void"):
        item.delete()
        messages.success(request, "Agreement deleted.")
        return redirect("admin_panel:client_detail", pk=item.client_id)
    return redirect(_back(request, reverse("admin_panel:agreement_edit", args=[item.pk])))


@staff_required
def agreement_template_edit(request, pk=None):
    item = get_object_or_404(AgreementTemplate, pk=pk) if pk else None
    form = AgreementTemplateForm(request.POST or None, instance=item)
    if request.method == "POST":
        if "delete" in request.POST and item:
            item.delete()
            messages.success(request, "Template deleted.")
            return redirect("admin_panel:agreements")
        if form.is_valid():
            form.save()
            messages.success(request, "Template saved.")
            return redirect("admin_panel:agreements")
    return render(request, "admin_panel/clients/template_form.html", {"form": form, "item": item})


# ---------------------------------------------------------------------------
# Reviews
# ---------------------------------------------------------------------------

@staff_required
def reviews(request):
    return render(request, "admin_panel/clients/reviews.html",
                  {"reviews": Review.objects.select_related("client", "project")})


@staff_required
@require_POST
def review_action(request, pk):
    r = get_object_or_404(Review, pk=pk)
    action = request.POST.get("action")
    if action == "approve":
        r.is_approved = not r.is_approved
        r.save(update_fields=["is_approved"])
        if r.is_approved and not r.allow_publish:
            messages.info(request, "Approved, but the client asked not to publish it, so it won't show on the site.")
        else:
            messages.success(request, "Shown on the home page." if r.is_approved else "Hidden from the home page.")
    elif action == "delete":
        r.delete()
        messages.success(request, "Review deleted.")
    return redirect("admin_panel:reviews")
