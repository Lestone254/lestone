from django import forms
from django.contrib.auth.forms import AuthenticationForm

from core.models import Education, Post, Project, SiteProfile

from .security import ThrottledLoginMixin


class StaffLoginForm(ThrottledLoginMixin, AuthenticationForm):
    error_messages = {**AuthenticationForm.error_messages,
                      "invalid_login": "That username and password don't match a staff account."}

    def confirm_login_allowed(self, user):
        super().confirm_login_allowed(user)
        if not user.is_staff:
            raise self.get_invalid_login_error()


class PostForm(forms.ModelForm):
    class Meta:
        model = Post
        fields = ["title", "slug", "topic", "excerpt", "body", "is_published", "published_at"]
        widgets = {
            "body": forms.Textarea(attrs={"rows": 22, "class": "mono"}),
            "excerpt": forms.Textarea(attrs={"rows": 2}),
            "published_at": forms.DateTimeInput(attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M"),
        }
        help_texts = {"slug": "The web address of the post. Left empty, it is made from the title."}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["slug"].required = False
        self.fields["published_at"].input_formats = ["%Y-%m-%dT%H:%M"]
        topics = Post.objects.exclude(topic="").order_by("topic").values_list("topic", flat=True).distinct()
        self.fields["topic"].widget.attrs["list"] = "topic-list"
        self.topic_suggestions = list(topics)


class ProjectForm(forms.ModelForm):
    class Meta:
        model = Project
        fields = ["title", "category", "summary", "description", "tech", "icon",
                  "live_url", "repo_url", "featured", "is_published", "order"]
        widgets = {
            "summary": forms.Textarea(attrs={"rows": 2}),
            "description": forms.Textarea(attrs={"rows": 8, "class": "mono"}),
        }


class ProfileForm(forms.ModelForm):
    class Meta:
        model = SiteProfile
        fields = ["tagline", "bio_short", "bio_long", "bio_extra", "stats", "skills",
                  "linkedin_url", "github_url", "data_portfolio_url", "cv_url"]
        widgets = {
            "bio_short": forms.Textarea(attrs={"rows": 3}),
            "bio_long": forms.Textarea(attrs={"rows": 4}),
            "bio_extra": forms.Textarea(attrs={"rows": 4}),
            "stats": forms.Textarea(attrs={"rows": 3, "class": "mono"}),
            "skills": forms.Textarea(attrs={"rows": 4, "class": "mono"}),
        }


class EducationForm(forms.ModelForm):
    class Meta:
        model = Education
        fields = ["title", "status", "detail", "icon", "order"]


class ReplyForm(forms.Form):
    reply = forms.CharField(min_length=5, max_length=5000, widget=forms.Textarea(attrs={"rows": 6}))
