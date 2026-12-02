import logging

from django.conf import settings
from django.contrib import messages
from django.contrib.syndication.views import Feed
from django.core.mail import EmailMessage
from django.core.paginator import Paginator
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse, reverse_lazy

from clients.models import Review

from .forms import ContactForm
from .models import Education, Post, Project, SiteProfile

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Data helpers
# ---------------------------------------------------------------------------

def _get_profile():
    """
    Your profile as the templates use it. The text is edited in the admin
    panel (/admin-panel/profile/) and stored in SiteProfile.
    """
    p = SiteProfile.load() or SiteProfile()
    return {
        "name": "Lestone Mandieka",
        "tagline": p.tagline,
        "bio_short": p.bio_short,
        "bio_long": p.bio_long,
        "bio_extra": p.bio_extra,
        "email": settings.CONTACT_EMAIL,
        "linkedin": p.linkedin_url,
        "github": p.github_url,
        "data_portfolio": p.data_portfolio_url,
        "stats": p.stats_list,
        "skills": p.skills_dict,
        "cv_url": p.cv_url,
        # Set to None when you don't have a photo yet
        "photo": None,
    }


# ---------------------------------------------------------------------------
# Views
# ---------------------------------------------------------------------------

def home(request):
    """
    Landing page — hero, bio, education, featured projects, latest posts,
    pitch and contact sections all on one page.
    """
    profile = _get_profile()
    context = {
        "profile": profile,
        "skills": profile["skills"],
        "education": Education.objects.all(),
        "projects": Project.objects.filter(is_published=True, featured=True)[:6],
        "posts": Post.objects.live()[:3],
        "reviews": Review.objects.filter(is_approved=True, allow_publish=True)[:6],
        "form": ContactForm(),
    }
    return render(request, "home.html", context)


def project_list(request):
    projects = list(Project.objects.filter(is_published=True))
    groups = [(label, [p for p in projects if p.category == key])
              for key, label in Project.CATEGORY_CHOICES]
    groups = [(label, items) for label, items in groups if items]
    return render(request, "projects.html", {"groups": groups, "profile": _get_profile()})


def post_list(request):
    posts = Post.objects.live()
    topic = request.GET.get("topic", "").strip()
    if topic:
        posts = posts.filter(topic__iexact=topic)
    page = Paginator(posts, 9).get_page(request.GET.get("page"))
    topics = (Post.objects.live().exclude(topic="")
              .order_by("topic").values_list("topic", flat=True).distinct())
    return render(request, "blog/list.html", {"page": page, "topic": topic, "topics": topics})


def post_detail(request, slug):
    # Staff can preview drafts; everyone else sees only published posts.
    posts = Post.objects.all() if request.user.is_staff else Post.objects.live()
    post = get_object_or_404(posts, slug=slug)
    more = Post.objects.live().exclude(pk=post.pk)[:3]
    return render(request, "blog/detail.html", {"post": post, "more": more})


def contact(request):
    if request.method != "POST":
        return redirect(reverse("home") + "#contact")

    form = ContactForm(request.POST)
    if not form.is_valid():
        return render(request, "contact.html", {"form": form, "profile": _get_profile()}, status=400)

    if form.is_spam():
        # Pretend it worked so bots don't learn anything.
        messages.success(request, "Thanks! Your message has been sent.")
        return redirect(reverse("home") + "#contact")

    msg = form.save()
    email = EmailMessage(
        subject=f"[mandieka.co.ke] {msg.subject or 'New message'} — from {msg.name}",
        body=f"{msg.message}\n\n— {msg.name} <{msg.email}>",
        from_email=settings.DEFAULT_FROM_EMAIL,
        to=[settings.CONTACT_EMAIL],
        reply_to=[msg.email],
    )
    try:
        email.send()
        msg.email_sent = True
        msg.save(update_fields=["email_sent"])
    except Exception:
        # The message is saved either way and can be read in the admin.
        logger.exception("Contact email could not be sent (message %s)", msg.pk)

    messages.success(request, "Thanks! Your message has been sent. I'll get back to you soon.")
    return redirect(reverse("home") + "#contact")


class LatestPostsFeed(Feed):
    title = "Lestone Mandieka — Blog"
    link = reverse_lazy("post_list")
    description = "Writing on data, engineering and building software."

    def items(self):
        return Post.objects.live()[:20]

    def item_title(self, item):
        return item.title

    def item_description(self, item):
        return item.summary

    def item_pubdate(self, item):
        return item.published_at
