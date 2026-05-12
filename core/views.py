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
            "Lestone Mandieka is an aspiring data engineer building a strong foundation in "
            "data systems, analytics, and cloud technologies through the ALX program. "
            "A passionate learner and emerging tech professional, Lestone is focused on "
            "developing scalable data solutions that drive innovation — particularly at the "
            "intersection of technology and the arts and film industry. "
        ),
        "bio_long": (
            "Lestone's goal is to bridge the gap between data and creativity by designing "
            "platforms that enhance storytelling, sharpen audience insights, and support digital "
            "content distribution. He is especially motivated by the potential of data "
            "engineering to empower creators and bring artistic content to global audiences in "
            "smarter, more accessible ways "
        ),
        "bio_extra": (
            "Through the ALX program, Lestone has completed multiple hands-on projects in "
            "data analysis, SQL, and Python — demonstrating both strong technical ability and a "
            "natural instinct for problem-solving. Beyond the technical, he brings clear "
            "communication and a collaborative work style that makes him an effective team "
            "member in any environment. Committed to continuous growth, Lestone is actively "
            "preparing to make a meaningful contribution to data-driven organizations and is "
            "eager to bring that energy to his next opportunity. "
        ),
        "email": "hello@lestone.dev",
        "linkedin": "#",
        "github": "#",
        "twitter": "#",
        "years_experience": 0,
        "projects_count": 0,
        "clients_count": 0,
        # Set to None when you don't have a photo yet
        "photo": None,
        # Set to None when you don't have a CV file yet
        "cv": None,
    }


def _get_skills():
    """Return the list of skill tags shown in the Bio section."""
    return [
        "Data Engineering",
        "SQL",
        "Django & Python",
        "Data Analysis",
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