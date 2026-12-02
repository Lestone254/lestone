from django.contrib import admin

from .models import ContactMessage, Post, Project


@admin.register(Project)
class ProjectAdmin(admin.ModelAdmin):
    list_display = ("title", "category", "featured", "is_published", "order")
    list_editable = ("featured", "is_published", "order")
    list_filter = ("category", "featured", "is_published")
    search_fields = ("title", "summary", "tech")


@admin.register(Post)
class PostAdmin(admin.ModelAdmin):
    list_display = ("title", "topic", "is_published", "published_at")
    list_filter = ("is_published", "topic")
    search_fields = ("title", "body", "topic")
    prepopulated_fields = {"slug": ("title",)}
    date_hierarchy = "published_at"


@admin.register(ContactMessage)
class ContactMessageAdmin(admin.ModelAdmin):
    list_display = ("name", "email", "subject", "created_at", "email_sent", "handled")
    list_editable = ("handled",)
    list_filter = ("handled", "email_sent")
    search_fields = ("name", "email", "subject", "message")
    readonly_fields = ("name", "email", "subject", "message", "created_at", "email_sent")

    def has_add_permission(self, request):
        return False


admin.site.site_header = "mandieka.co.ke admin"
admin.site.site_title = "mandieka.co.ke admin"
