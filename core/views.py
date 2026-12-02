import logging

from django.conf import settings
from django.contrib import messages
from django.contrib.syndication.views import Feed
from django.core.mail import EmailMessage
from django.core.paginator import Paginator
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse, reverse_lazy

from .forms import ContactForm
from .models import Post, Project

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Data helpers
# ---------------------------------------------------------------------------

def _get_profile():
    """
    Central place for your personal profile data.
    Projects and blog posts live in the database (edit them in /admin/);
    the text about you lives here.
    """
    return {
        "name": "Lestone Mandieka",
        "tagline": "Engineering processes, data and software that work.",
        "bio_short": (
            "Industrial engineer turned data and software builder. I hold a BEng in Industrial "
            "and Textile Engineering, I'm studying for an MSc in Industrial Engineering, and I'm "
            "training in Data Analytics and Data Engineering with ALX — while building and "
            "running live web platforms in Kenya."
        ),
        "bio_long": (
            "My background is in industrial engineering: understanding how work flows, where it "
            "gets stuck and how to measure it. I now apply that same thinking to data and "
            "software — cleaning and analysing data with SQL and Python, designing pipelines that "
            "move it reliably, and building the Django platforms that produce it."
        ),
        "bio_extra": (
            "I have designed, built and deployed two production platforms: Nywele Nyumbani, a "
            "home hair and beauty booking service, and KujaConnect, a marketplace for personalised "
            "celebrity video messages with escrowed payments. Both run on Django with mobile apps "
            "for the service providers. I'm especially interested in using data to help creative "
            "and service businesses understand their customers and grow."
        ),
        "email": settings.CONTACT_EMAIL,
        "linkedin": "https://www.linkedin.com/in/lestone-mandieka",
        "github": "https://github.com/Lestone254",
        "data_portfolio": "https://datascienceportfol.io/lestonemandieka",
        # Shown under the hero heading
        "stats": [
            ("2", "Live platforms built"),
            ("BEng", "Industrial & Textile Eng."),
            ("MSc", "Industrial Eng. — ongoing"),
        ],
        # Set to None when you don't have a photo yet
        "photo": None,
        # Set to None when you don't have a CV file yet
        "cv": None,
    }


def _get_education():
    """Degrees and programmes, newest first."""
    return [
        {
            "title": "MSc. Industrial Engineering",
            "status": "In progress",
            "detail": "Operations, systems optimisation and data-driven decision making.",
            "icon": "school",
        },
        {
            "title": "ALX Data Engineering",
            "status": "In progress",
            "detail": "Data pipelines, ETL, data modelling and warehousing with Python and SQL.",
            "icon": "storage",
        },
        {
            "title": "ALX Data Analytics",
            "status": "In progress",
            "detail": "Spreadsheets, SQL, Python and dashboards to turn data into decisions.",
            "icon": "monitoring",
        },
        {
            "title": "BEng. Industrial and Textile Engineering",
            "status": "Completed",
            "detail": "Production systems, quality, process improvement and textile technology.",
            "icon": "precision_manufacturing",
        },
    ]


def _get_skills():
    """Skill tags shown in the Bio section, grouped."""
    return {
        "Data": ["SQL", "Python", "Pandas", "Data Analysis", "Data Visualisation", "ETL & Data Pipelines", "Data Modelling"],
        "Software": ["Django", "REST APIs", "MySQL & PostgreSQL", "React Native (Expo)", "M-Pesa & Paystack", "Linux & cPanel"],
        "Engineering": ["Process Improvement", "Operations Analysis", "Quality Management", "Production Planning"],
    }


# ---------------------------------------------------------------------------
# Views
# ---------------------------------------------------------------------------

def home(request):
    """
    Landing page — hero, bio, education, featured projects, latest posts,
    pitch and contact sections all on one page.
    """
    context = {
        "profile": _get_profile(),
        "skills": _get_skills(),
        "education": _get_education(),
        "projects": Project.objects.filter(is_published=True, featured=True)[:6],
        "posts": Post.objects.live()[:3],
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
