from django.shortcuts import render


# ---------------------------------------------------------------------------
# Data helpers
# ---------------------------------------------------------------------------

def _get_profile():
    """
    Central place for your personal profile data.
    Replace the hard-coded values with database lookups or settings once
    you wire up models / environment variables.
    """
    return {
        "name": "Lestone Mandieka",
        "tagline": "Building Digital Experiences that Scale.",
        "bio_short": (
            "A multi-disciplinary software engineer specialising in "
            "high-performance cloud infrastructure and elegant user "
            "interfaces for enterprise-level platforms."
        ),
        "bio_long": (
            "With over a decade of experience in software engineering, "
            "I bridge the gap between technical complexity and user-centric "
            "design. My approach is rooted in precision, authority, and clarity."
        ),
        "bio_extra": (
            "I have led teams at growing startups and established companies to "
            "deliver scalable solutions that process millions of transactions "
            "daily — always maintaining a focus on performance and code quality."
        ),
        "email": "hello@lestone.dev",
        "linkedin": "#",
        "github": "#",
        "twitter": "#",
        "years_experience": 5,
        "projects_count": 10,
        "clients_count": 5,
        # Set to None when you don't have a photo yet
        "photo": None,
        # Set to None when you don't have a CV file yet
        "cv": None,
    }


def _get_skills():
    """Return the list of skill tags shown in the Bio section."""
    return [
        "System Architecture",
        "React & Next.js",
        "Django & Python",
        "Cloud Infrastructure",
        "PostgreSQL",
        "Product Strategy",
        "DevOps & CI/CD",
        "REST & GraphQL",
    ]


# ---------------------------------------------------------------------------
# Views
# ---------------------------------------------------------------------------

def home(request):
    """
    Landing page — renders the hero, bio, portfolio CTA, pitch,
    and contact sections all on one page.
    """
    context = {
        "profile": _get_profile(),
        "skills": _get_skills(),
    }
    return render(request, "home.html", context)