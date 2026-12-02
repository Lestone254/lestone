from django.db import migrations

PROFILE = {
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
    "stats": "2 | Live platforms built\nBEng | Industrial & Textile Eng.\nMSc | Industrial Eng. — ongoing",
    "skills": (
        "Data: SQL, Python, Pandas, Data Analysis, Data Visualisation, ETL & Data Pipelines, Data Modelling\n"
        "Software: Django, REST APIs, MySQL & PostgreSQL, React Native (Expo), M-Pesa & Paystack, Linux & cPanel\n"
        "Engineering: Process Improvement, Operations Analysis, Quality Management, Production Planning"
    ),
    "linkedin_url": "https://www.linkedin.com/in/lestone-mandieka",
    "github_url": "https://github.com/Lestone254",
    "data_portfolio_url": "https://datascienceportfol.io/lestonemandieka",
}

EDUCATION = [
    ("MSc. Industrial Engineering", "in_progress",
     "Operations, systems optimisation and data-driven decision making.", "school"),
    ("ALX Data Engineering", "in_progress",
     "Data pipelines, ETL, data modelling and warehousing with Python and SQL.", "storage"),
    ("ALX Data Analytics", "in_progress",
     "Spreadsheets, SQL, Python and dashboards to turn data into decisions.", "monitoring"),
    ("BEng. Industrial and Textile Engineering", "completed",
     "Production systems, quality, process improvement and textile technology.", "precision_manufacturing"),
]


def seed(apps, schema_editor):
    SiteProfile = apps.get_model("core", "SiteProfile")
    Education = apps.get_model("core", "Education")
    SiteProfile.objects.get_or_create(pk=1, defaults=PROFILE)
    if not Education.objects.exists():
        for i, (title, status, detail, icon) in enumerate(EDUCATION, start=1):
            Education.objects.create(title=title, status=status, detail=detail, icon=icon, order=i)


class Migration(migrations.Migration):

    dependencies = [
        ("core", "0003_profile_education_replies"),
    ]

    operations = [
        migrations.RunPython(seed, migrations.RunPython.noop),
    ]
