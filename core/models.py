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

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.name} — {self.subject or 'No subject'}"
