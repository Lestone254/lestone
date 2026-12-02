import os

from django import forms
from django.conf import settings
from django.contrib.auth.forms import AuthenticationForm, PasswordResetForm

from admin_panel.security import ThrottledLoginMixin

from .models import (Agreement, AgreementTemplate, ChangeRequest, Client, ClientProject, Invoice, Lead,
                     Milestone, Payment, Review)

ALLOWED_FILE_TYPES = {
    ".pdf", ".doc", ".docx", ".xls", ".xlsx", ".csv", ".ppt", ".pptx", ".txt", ".md", ".json",
    ".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg", ".zip", ".mp4", ".mov", ".mp3",
}


# ---------------------------------------------------------------------------
# Public intake form
# ---------------------------------------------------------------------------

class LeadForm(forms.ModelForm):
    # Honeypot: hidden from people, bots tend to fill it in.
    website = forms.CharField(required=False, widget=forms.TextInput(attrs={"tabindex": "-1", "autocomplete": "off"}))

    class Meta:
        model = Lead
        fields = ["name", "email", "phone", "company", "service", "budget", "timeline", "brief"]
        widgets = {
            "name": forms.TextInput(attrs={"autocomplete": "name"}),
            "email": forms.EmailInput(attrs={"autocomplete": "email"}),
            "phone": forms.TextInput(attrs={"autocomplete": "tel", "placeholder": "Optional"}),
            "company": forms.TextInput(attrs={"autocomplete": "organization", "placeholder": "Optional"}),
            "brief": forms.Textarea(attrs={"rows": 6, "placeholder": "The problem, who it's for, what done looks like, links to anything that helps."}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name in ("service", "budget", "timeline"):
            self.fields[name].choices = [("", "Choose…")] + list(self.fields[name].choices)[1:]

    def is_spam(self):
        return bool(self.cleaned_data.get("website"))


# ---------------------------------------------------------------------------
# Client portal
# ---------------------------------------------------------------------------

class PortalLoginForm(ThrottledLoginMixin, AuthenticationForm):
    username = forms.EmailField(label="Email", widget=forms.EmailInput(attrs={"autofocus": True, "autocomplete": "email"}))

    def clean_username(self):
        return self.cleaned_data["username"].strip().lower()

    def confirm_login_allowed(self, user):
        super().confirm_login_allowed(user)
        if not hasattr(user, "client"):
            raise forms.ValidationError("This account isn't a client account.", code="not_client")


class ClientPasswordResetForm(PasswordResetForm):
    """Only client accounts can reset through the portal; staff use the admin panel."""

    def get_users(self, email):
        return (u for u in super().get_users(email) if hasattr(u, "client") and not u.is_staff)


class SignForm(forms.Form):
    """Typed-name signature: the client types their full name and ticks the box."""
    full_name = forms.CharField(max_length=160, label="Type your full name to sign")
    agree = forms.BooleanField(label="I have read this and agree to it. I understand that typing my name is my electronic signature.")

    def clean_full_name(self):
        name = " ".join(self.cleaned_data["full_name"].split())
        if len(name) < 3 or " " not in name:
            raise forms.ValidationError("Please type your full name (first and last).")
        return name


class CommentForm(forms.Form):
    body = forms.CharField(max_length=5000, widget=forms.Textarea(attrs={"rows": 3, "placeholder": "Write a message…"}))
    milestone = forms.IntegerField(required=False, widget=forms.HiddenInput)


class FileUploadForm(forms.Form):
    file = forms.FileField()
    note = forms.CharField(max_length=300, required=False)
    milestone = forms.IntegerField(required=False, widget=forms.HiddenInput)

    def clean_file(self):
        f = self.cleaned_data["file"]
        ext = os.path.splitext(f.name)[1].lower()
        if ext not in ALLOWED_FILE_TYPES:
            raise forms.ValidationError(f"Files of type {ext or '(none)'} can't be uploaded. Zip it first if needed.")
        if f.size > settings.CLIENT_FILE_MAX_MB * 1024 * 1024:
            raise forms.ValidationError(f"Files must be under {settings.CLIENT_FILE_MAX_MB} MB.")
        return f


class RevisionForm(forms.Form):
    note = forms.CharField(min_length=5, max_length=3000, widget=forms.Textarea(attrs={"rows": 3}),
                           label="What should change?")


class ChangeRequestForm(forms.ModelForm):
    class Meta:
        model = ChangeRequest
        fields = ["title", "description"]
        labels = {"title": "What do you need?", "description": "Details"}
        widgets = {"description": forms.Textarea(attrs={"rows": 4, "placeholder": "Extra features, more time, a change of direction…"})}


class ReviewForm(forms.ModelForm):
    rating = forms.TypedChoiceField(choices=[(i, f"{i} star{'s' if i > 1 else ''}") for i in range(5, 0, -1)],
                                    coerce=int, widget=forms.RadioSelect)

    class Meta:
        model = Review
        fields = ["rating", "title", "body", "display_name", "role", "allow_publish"]
        widgets = {"body": forms.Textarea(attrs={"rows": 5, "placeholder": "What was it like working together? What changed for you?"}),
                   "title": forms.TextInput(attrs={"placeholder": "Optional headline"})}


# ---------------------------------------------------------------------------
# Admin panel
# ---------------------------------------------------------------------------

class ClientForm(forms.ModelForm):
    send_invite = forms.BooleanField(required=False, initial=True,
                                     label="Email them an invite to the client portal now")

    class Meta:
        model = Client
        fields = ["name", "email", "company", "phone", "notes"]
        widgets = {"notes": forms.Textarea(attrs={"rows": 3})}

    def clean_email(self):
        return self.cleaned_data["email"].strip().lower()


class ClientProjectForm(forms.ModelForm):
    class Meta:
        model = ClientProject
        fields = ["title", "summary", "status", "proposal", "proposal_valid_until", "start_date", "due_date", "currency"]
        widgets = {
            "proposal": forms.Textarea(attrs={"rows": 10, "class": "mono"}),
            "proposal_valid_until": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
            "start_date": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
            "due_date": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
        }


class MilestoneForm(forms.ModelForm):
    class Meta:
        model = Milestone
        fields = ["title", "description", "amount", "due_date", "order"]
        widgets = {
            "description": forms.Textarea(attrs={"rows": 2}),
            "due_date": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
        }


MilestoneFormSet = forms.inlineformset_factory(
    ClientProject, Milestone, form=MilestoneForm, extra=1, can_delete=True,
)


class InvoiceForm(forms.ModelForm):
    class Meta:
        model = Invoice
        fields = ["title", "milestone", "amount", "currency", "due_date", "notes"]
        widgets = {
            "due_date": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
            "notes": forms.Textarea(attrs={"rows": 3}),
        }

    def __init__(self, *args, project=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["milestone"].queryset = project.milestones.all() if project else Milestone.objects.none()
        self.fields["milestone"].required = False


class ManualPaymentForm(forms.Form):
    method = forms.ChoiceField(choices=[c for c in Payment.METHOD_CHOICES if c[0] != "paystack"])
    reference = forms.CharField(max_length=100, required=False, help_text="e.g. the M-Pesa code. Left empty, one is made up.")

    def clean_reference(self):
        ref = self.cleaned_data["reference"].strip().upper()
        if ref and Payment.objects.filter(reference=ref).exists():
            raise forms.ValidationError("A payment with that reference is already recorded.")
        return ref


class AgreementForm(forms.ModelForm):
    template = forms.ModelChoiceField(queryset=AgreementTemplate.objects.all(), required=False,
                                      help_text="Starting from a template fills in the text below.")

    class Meta:
        model = Agreement
        fields = ["kind", "title", "project", "body"]
        widgets = {"body": forms.Textarea(attrs={"rows": 18, "class": "mono"})}

    def __init__(self, *args, client=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["project"].queryset = client.projects.all() if client else ClientProject.objects.none()
        self.fields["project"].required = False
        self.fields["body"].required = False
        self.fields["title"].required = False

    def clean(self):
        data = super().clean()
        if not data.get("template"):
            if not data.get("body"):
                self.add_error("body", "Write the agreement or pick a template.")
            if not data.get("title"):
                self.add_error("title", "Give the agreement a title.")
        return data


class AgreementTemplateForm(forms.ModelForm):
    class Meta:
        model = AgreementTemplate
        fields = ["name", "kind", "body"]
        widgets = {"body": forms.Textarea(attrs={"rows": 22, "class": "mono"})}


class QuoteForm(forms.Form):
    amount = forms.DecimalField(max_digits=12, decimal_places=2, min_value=0)
    extra_days = forms.IntegerField(min_value=0, initial=0, label="Extra days")
    note = forms.CharField(required=False, max_length=2000, widget=forms.Textarea(attrs={"rows": 2}))
