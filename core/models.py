from math import ceil

from django.db import models
from django.urls import reverse
from django.utils import timezone
from django.utils.html import strip_tags
from django.utils.text import Truncator, slugify
from markdown_it import MarkdownIt


class Project(models.Model):
    """A piece of work shown on the home page and on /projects/."""

    CATEGORY_CHOICES = [
        ("software", "Software"),
        ("data", "Data"),
        ("engineering", "Industrial Engineering"),
    ]

    title = models.CharField(max_length=120)
    category = models.CharField(max_length=20, choices=CATEGORY_CHOICES, default="software")
    summary = models.CharField(max_length=240, help_text="One or two sentences shown on the card.")
    description = models.TextField(blank=True, help_text="Longer write-up. Markdown is supported.")
    tech = models.CharField(max_length=240, blank=True, help_text="Comma-separated, e.g. Django, MySQL, M-Pesa")
    icon = models.CharField(max_length=60, default="code", help_text="Material Symbols name, see fonts.google.com/icons")
    live_url = models.URLField(blank=True)
    repo_url = models.URLField(blank=True)
    featured = models.BooleanField(default=True, help_text="Show on the home page.")
    is_published = models.BooleanField(default=True)
    order = models.PositiveIntegerField(default=0, help_text="Lower numbers are shown first.")

    class Meta:
        ordering = ["order", "title"]

    def __str__(self):
        return self.title

    @property
    def tech_list(self):
        return [t.strip() for t in self.tech.split(",") if t.strip()]


class PostQuerySet(models.QuerySet):
    def live(self):
        return self.filter(is_published=True, published_at__lte=timezone.now())


class Post(models.Model):
    """A blog post. The body is written in Markdown in the admin."""

    title = models.CharField(max_length=200)
    slug = models.SlugField(max_length=200, unique=True, blank=True)
    topic = models.CharField(max_length=60, blank=True, help_text="e.g. Data Engineering, Industrial Engineering, Career")
    excerpt = models.CharField(max_length=300, blank=True, help_text="Shown in the list. Left empty, the start of the body is used.")
    body = models.TextField(help_text="Markdown: ## headings, **bold**, *italic*, [links](https://…), - lists, ```code```.")
    is_published = models.BooleanField(default=False, help_text="Leave off to keep it as a draft.")
    published_at = models.DateTimeField(default=timezone.now, help_text="A future date schedules the post.")
    updated_at = models.DateTimeField(auto_now=True)

    objects = PostQuerySet.as_manager()

    class Meta:
        ordering = ["-published_at"]

    def __str__(self):
        return self.title

    def save(self, *args, **kwargs):
        if not self.slug:
            base = slugify(self.title)[:190] or "post"
            slug, n = base, 2
            while Post.objects.filter(slug=slug).exclude(pk=self.pk).exists():
                slug, n = f"{base}-{n}", n + 1
            self.slug = slug
        super().save(*args, **kwargs)

    def get_absolute_url(self):
        return reverse("post_detail", args=[self.slug])

    @property
    def summary(self):
        """The excerpt, or the start of the body as plain text (no Markdown symbols)."""
        if self.excerpt:
            return self.excerpt
        text = strip_tags(MarkdownIt("js-default").render(self.body))
        return Truncator(" ".join(text.split())).words(32)

    @property
    def status(self):
        """"draft", "scheduled" (published with a future date) or "published"."""
        if not self.is_published:
            return "draft"
        return "scheduled" if self.published_at > timezone.now() else "published"

    @property
    def reading_minutes(self):
        return max(1, ceil(len(self.body.split()) / 200))


class ContactMessage(models.Model):
    """Every message sent through the contact form, kept even if the email fails."""

    name = models.CharField(max_length=120)
    email = models.EmailField()
    subject = models.CharField(max_length=200, blank=True)
    message = models.TextField(max_length=5000)
    created_at = models.DateTimeField(auto_now_add=True)
    email_sent = models.BooleanField(default=False)
    handled = models.BooleanField(default=False)
    reply_text = models.TextField(blank=True)
    replied_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.name} — {self.subject or 'No subject'}"


class SiteProfile(models.Model):
    """The text about you on the home page. There is only ever one row (pk=1)."""

    tagline = models.CharField(max_length=160)
    bio_short = models.TextField("Intro", help_text="Under your name at the top of the home page.")
    bio_long = models.TextField("About me", blank=True)
    bio_extra = models.TextField("About me (second paragraph)", blank=True)
    stats = models.TextField(
        blank=True,
        help_text="One per line as value | label, e.g. 2 | Live platforms built",
    )
    skills = models.TextField(
        blank=True,
        help_text="One group per line as Group: skill, skill, e.g. Data: SQL, Python",
    )
    linkedin_url = models.URLField(blank=True)
    github_url = models.URLField(blank=True)
    data_portfolio_url = models.URLField(blank=True)
    cv_url = models.URLField("CV link", blank=True, help_text="A link to your CV, e.g. a Google Drive PDF.")
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return "Site profile"

    @classmethod
    def load(cls):
        return cls.objects.filter(pk=1).first()

    @property
    def stats_list(self):
        rows = []
        for line in self.stats.splitlines():
            value, sep, label = line.partition("|")
            if sep and value.strip():
                rows.append((value.strip(), label.strip()))
        return rows

    @property
    def skills_dict(self):
        groups = {}
        for line in self.skills.splitlines():
            group, sep, items = line.partition(":")
            if sep and group.strip():
                groups[group.strip()] = [i.strip() for i in items.split(",") if i.strip()]
        return groups


class Education(models.Model):
    STATUS_CHOICES = [("in_progress", "In progress"), ("completed", "Completed")]

    title = models.CharField(max_length=160)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="in_progress")
    detail = models.CharField(max_length=240, blank=True)
    icon = models.CharField(max_length=60, default="school", help_text="Material Symbols name")
    order = models.PositiveIntegerField(default=0, help_text="Lower numbers are shown first.")

    class Meta:
        ordering = ["order", "pk"]
        verbose_name_plural = "education"

    def __str__(self):
        return self.title
