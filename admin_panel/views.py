import logging
from functools import wraps

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.mail import EmailMessage
from django.core.paginator import Paginator
from django.db.models import Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from clients.models import Agreement, ChangeRequest, Invoice, Lead
from core.models import ContactMessage, Education, Post, Project, SiteProfile
from core.templatetags.markdown_tags import markdown

from .forms import EducationForm, PostForm, ProfileForm, ProjectForm, ReplyForm

logger = logging.getLogger(__name__)


def staff_required(view):
    """Signed-in staff only; everyone else is sent to the panel's login page."""
    @login_required(login_url="admin_panel:login")
    @wraps(view)
    def wrapper(request, *args, **kwargs):
        if not request.user.is_staff:
            raise PermissionDenied
        return view(request, *args, **kwargs)
    return wrapper


def _back(request, default):
    """Where to go after a POST: the form's "next" if it points at this site, else default."""
    nxt = request.POST.get("next", "")
    if nxt and url_has_allowed_host_and_scheme(nxt, {request.get_host()}, request.is_secure()):
        return nxt
    return default


# ---------------------------------------------------------------------------
# Dashboard
# ---------------------------------------------------------------------------

@staff_required
def dashboard(request):
    now = timezone.now()
    new_messages = ContactMessage.objects.filter(handled=False)
    attention = [
        {"label": "New messages", "count": new_messages.count(), "icon": "mail",
         "tone": "red", "url": "admin_panel:messages"},
        {"label": "Draft posts", "count": Post.objects.filter(is_published=False).count(),
         "icon": "edit_note", "tone": "amber", "url": "admin_panel:posts", "query": "?show=drafts"},
        {"label": "Scheduled posts", "count": Post.objects.filter(is_published=True, published_at__gt=now).count(),
         "icon": "schedule", "tone": "blue", "url": "admin_panel:posts", "query": "?show=scheduled"},
        {"label": "Emails not sent", "count": ContactMessage.objects.filter(email_sent=False).count(),
         "icon": "mail_lock", "tone": "orange", "url": "admin_panel:messages", "query": "?show=unsent"},
        {"label": "New enquiries", "count": Lead.objects.filter(status="new").count(),
         "icon": "person_search", "tone": "purple", "url": "admin_panel:leads"},
        {"label": "Change requests to quote", "count": ChangeRequest.objects.filter(status="requested").count(),
         "icon": "edit_square", "tone": "amber", "url": "admin_panel:clients"},
        {"label": "Overdue invoices", "count": Invoice.objects.filter(status="sent", due_date__lt=timezone.localdate()).count(),
         "icon": "running_with_errors", "tone": "red", "url": "admin_panel:invoices", "query": "?show=overdue"},
        {"label": "Awaiting signature", "count": Agreement.objects.filter(status="sent").count(),
         "icon": "signature", "tone": "blue", "url": "admin_panel:agreements", "query": "?show=sent"},
    ]
    context = {
        "attention": attention,
        "stats": [
            ("Published posts", Post.objects.live().count(), "article", "blue"),
            ("Projects on site", Project.objects.filter(is_published=True).count(), "work", "purple"),
            ("Messages this month", ContactMessage.objects.filter(
                created_at__year=now.year, created_at__month=now.month).count(), "forum", "green"),
            ("Education entries", Education.objects.count(), "school", "amber"),
        ],
        "recent_messages": new_messages[:5],
        "recent_posts": Post.objects.all()[:5],
    }
    return render(request, "admin_panel/dashboard.html", context)


# ---------------------------------------------------------------------------
# Blog posts
# ---------------------------------------------------------------------------

@staff_required
def posts(request):
    now = timezone.now()
    show = request.GET.get("show", "all")
    q = request.GET.get("q", "").strip()
    filters = {
        "all": Q(),
        "published": Q(is_published=True, published_at__lte=now),
        "scheduled": Q(is_published=True, published_at__gt=now),
        "drafts": Q(is_published=False),
    }
    if show not in filters:
        show = "all"
    qs = Post.objects.filter(filters[show])
    if q:
        qs = qs.filter(Q(title__icontains=q) | Q(topic__icontains=q) | Q(body__icontains=q))
    tabs = [(key, key.title(), Post.objects.filter(f).count()) for key, f in filters.items()]
    page = Paginator(qs, 20).get_page(request.GET.get("page"))
    return render(request, "admin_panel/posts.html",
                  {"page": page, "show": show, "q": q, "tabs": tabs, "now": now})


@staff_required
def post_edit(request, pk=None):
    post = get_object_or_404(Post, pk=pk) if pk else None
    form = PostForm(request.POST or None, instance=post)
    if request.method == "POST" and form.is_valid():
        post = form.save()
        messages.success(request, f"Saved “{post.title}”.")
        if "continue" in request.POST:
            return redirect("admin_panel:post_edit", pk=post.pk)
        return redirect("admin_panel:posts")
    return render(request, "admin_panel/post_form.html", {"form": form, "post": post})


@staff_required
@require_POST
def post_action(request, pk):
    post = get_object_or_404(Post, pk=pk)
    action = request.POST.get("action")
    if action == "publish":
        post.is_published = True
        if post.published_at > timezone.now():
            post.published_at = timezone.now()
        post.save()
        messages.success(request, f"Published “{post.title}”.")
    elif action == "unpublish":
        post.is_published = False
        post.save()
        messages.success(request, f"“{post.title}” is now a draft.")
    elif action == "delete":
        post.delete()
        messages.success(request, f"Deleted “{post.title}”.")
    return redirect(_back(request, "admin_panel:posts"))


@staff_required
@require_POST
def markdown_preview(request):
    return HttpResponse(markdown(request.POST.get("text", "")))


# ---------------------------------------------------------------------------
# Projects
# ---------------------------------------------------------------------------

@staff_required
def projects(request):
    return render(request, "admin_panel/projects.html", {"projects": Project.objects.all()})


@staff_required
def project_edit(request, pk=None):
    project = get_object_or_404(Project, pk=pk) if pk else None
    initial = {} if project else {"order": (Project.objects.order_by("-order").values_list("order", flat=True).first() or 0) + 1}
    form = ProjectForm(request.POST or None, instance=project, initial=initial)
    if request.method == "POST" and form.is_valid():
        project = form.save()
        messages.success(request, f"Saved “{project.title}”.")
        return redirect("admin_panel:projects")
    return render(request, "admin_panel/project_form.html", {"form": form, "project": project})


@staff_required
@require_POST
def project_action(request, pk):
    project = get_object_or_404(Project, pk=pk)
    action = request.POST.get("action")
    if action in ("featured", "is_published"):
        setattr(project, action, not getattr(project, action))
        project.save(update_fields=[action])
    elif action in ("up", "down"):
        ordered = list(Project.objects.all())
        i = ordered.index(project)
        j = i - 1 if action == "up" else i + 1
        if 0 <= j < len(ordered):
            ordered[i], ordered[j] = ordered[j], ordered[i]
            for n, p in enumerate(ordered, start=1):
                if p.order != n:
                    p.order = n
                    p.save(update_fields=["order"])
    elif action == "delete":
        project.delete()
        messages.success(request, f"Deleted “{project.title}”.")
    return redirect("admin_panel:projects")


# ---------------------------------------------------------------------------
# Contact messages
# ---------------------------------------------------------------------------

@staff_required
def inbox(request):
    show = request.GET.get("show", "new")
    q = request.GET.get("q", "").strip()
    filters = {
        "new": Q(handled=False),
        "handled": Q(handled=True),
        "unsent": Q(email_sent=False),
        "all": Q(),
    }
    labels = {"new": "New", "handled": "Handled", "unsent": "Email not sent", "all": "All"}
    if show not in filters:
        show = "new"
    qs = ContactMessage.objects.filter(filters[show])
    if q:
        qs = qs.filter(Q(name__icontains=q) | Q(email__icontains=q) | Q(subject__icontains=q) | Q(message__icontains=q))
    tabs = [(key, labels[key], ContactMessage.objects.filter(f).count()) for key, f in filters.items()]
    opened = None
    if request.GET.get("open", "").isdigit():
        opened = ContactMessage.objects.filter(pk=request.GET["open"]).first()
    page = Paginator(qs, 25).get_page(request.GET.get("page"))
    return render(request, "admin_panel/messages.html", {
        "page": page, "show": show, "q": q, "tabs": tabs, "opened": opened, "reply_form": ReplyForm(),
    })


@staff_required
@require_POST
def message_action(request, pk):
    msg = get_object_or_404(ContactMessage, pk=pk)
    action = request.POST.get("action")
    back = _back(request, "admin_panel:messages")
    if action == "reply":
        form = ReplyForm(request.POST)
        if not form.is_valid():
            messages.error(request, "Write a reply of at least 5 characters.")
            return redirect(back)
        text = form.cleaned_data["reply"]
        quoted = "\n".join("> " + line for line in msg.message.splitlines())
        email = EmailMessage(
            subject=f"Re: {msg.subject or 'Your message on mandieka.co.ke'}",
            body=f"Hi {msg.name},\n\n{text}\n\n— Lestone Mandieka\nhttps://mandieka.co.ke\n\n{quoted}",
            from_email=settings.DEFAULT_FROM_EMAIL,
            to=[msg.email],
            reply_to=[settings.CONTACT_EMAIL],
        )
        try:
            email.send()
        except Exception:
            logger.exception("Reply to contact message %s could not be sent", msg.pk)
            messages.error(request, "The reply could not be sent. Please try again, or email them directly.")
            return redirect(back)
        msg.reply_text = text
        msg.replied_at = timezone.now()
        msg.handled = True
        msg.save(update_fields=["reply_text", "replied_at", "handled"])
        messages.success(request, f"Reply sent to {msg.email}.")
    elif action == "handled":
        msg.handled = not msg.handled
        msg.save(update_fields=["handled"])
    elif action == "delete":
        msg.delete()
        messages.success(request, "Message deleted.")
        return redirect("admin_panel:messages")
    return redirect(back)


# ---------------------------------------------------------------------------
# Profile & education
# ---------------------------------------------------------------------------

@staff_required
def profile(request):
    instance = SiteProfile.load() or SiteProfile(pk=1)
    form = ProfileForm(request.POST or None, instance=instance)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Profile saved. The home page shows it straight away.")
        return redirect("admin_panel:profile")
    return render(request, "admin_panel/profile.html", {"form": form, "education": Education.objects.all()})


@staff_required
def education_edit(request, pk=None):
    item = get_object_or_404(Education, pk=pk) if pk else None
    initial = {} if item else {"order": (Education.objects.order_by("-order").values_list("order", flat=True).first() or 0) + 1}
    form = EducationForm(request.POST or None, instance=item, initial=initial)
    if request.method == "POST":
        if "delete" in request.POST and item:
            item.delete()
            messages.success(request, f"Removed “{item.title}”.")
            return redirect("admin_panel:profile")
        if form.is_valid():
            item = form.save()
            messages.success(request, f"Saved “{item.title}”.")
            return redirect("admin_panel:profile")
    return render(request, "admin_panel/education_form.html", {"form": form, "item": item})
