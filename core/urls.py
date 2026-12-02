# urls.py
from django.urls import path
from . import views

urlpatterns = [
    path("", views.home, name="home"),
    path("projects/", views.project_list, name="project_list"),
    path("blog/", views.post_list, name="post_list"),
    path("blog/feed/", views.LatestPostsFeed(), name="post_feed"),
    path("blog/<slug:slug>/", views.post_detail, name="post_detail"),
    path("contact/", views.contact, name="contact"),
]
