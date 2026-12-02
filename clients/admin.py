from django.contrib import admin

from .models import (Activity, Agreement, AgreementTemplate, ChangeRequest, Client, ClientProject, Comment, Invoice,
                     Lead, Milestone, Payment, ProjectFile, Review)

# Day-to-day work happens in /admin-panel/; these are for looking things up.
for model in (Activity, AgreementTemplate, ChangeRequest, Client, ClientProject, Comment, Lead, Milestone,
              Payment, ProjectFile, Review, Invoice):
    admin.site.register(model)


@admin.register(Agreement)
class AgreementAdmin(admin.ModelAdmin):
    list_display = ("title", "client", "status", "signed_at", "signer_name")
    readonly_fields = ("signed_at", "signer_name", "signer_email", "signer_ip", "signer_user_agent", "body_hash")
