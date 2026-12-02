from django.db import migrations

PROJECTS = [
    {
        "title": "Nywele Nyumbani",
        "category": "software",
        "icon": "content_cut",
        "summary": "A booking platform for home hair and beauty services in Kenya: clients book vetted stylists who come to them.",
        "description": (
            "- Client booking flow, stylist profiles, reviews and an admin back office\n"
            "- Email and SMS notifications with templates the team edits themselves\n"
            "- A companion mobile app for stylists, built with Expo\n"
            "- Deployed and maintained in production on cPanel"
        ),
        "tech": "Django, Python, Tailwind CSS, React Native (Expo), Google Analytics",
        "live_url": "https://www.nywelenyumbani.co.ke",
        "order": 1,
    },
    {
        "title": "KujaConnect",
        "category": "software",
        "icon": "videocam",
        "summary": "A marketplace where fans and businesses book personalised video messages from Kenyan celebrities.",
        "description": (
            "- Payments held in escrow until the video is delivered, through Paystack\n"
            "- Star verification (KYC), payouts with withholding tax, and rankings driven by ratings and demand\n"
            "- A mobile app for stars to record and deliver requests, built with Expo\n"
            "- Deployed and maintained in production"
        ),
        "tech": "Django, MySQL, Paystack, React Native (Expo), Scheduled jobs",
        "live_url": "https://kujaconnect.co.ke",
        "order": 2,
    },
    {
        "title": "ALX Data Analytics Projects",
        "category": "data",
        "icon": "monitoring",
        "summary": "Cleaning, analysing and visualising real datasets with spreadsheets, SQL and Python as part of the ALX programme.",
        "description": "The full set of notebooks, queries and dashboards is on my data science portfolio.",
        "tech": "SQL, Python, Pandas, Spreadsheets, Dashboards",
        "live_url": "https://datascienceportfol.io/lestonemandieka",
        "order": 3,
    },
]


def seed(apps, schema_editor):
    Project = apps.get_model("core", "Project")
    for data in PROJECTS:
        Project.objects.get_or_create(title=data["title"], defaults=data)


def unseed(apps, schema_editor):
    Project = apps.get_model("core", "Project")
    Project.objects.filter(title__in=[p["title"] for p in PROJECTS]).delete()


class Migration(migrations.Migration):

    dependencies = [
        ("core", "0001_projects_blog_contact"),
    ]

    operations = [
        migrations.RunPython(seed, unseed),
    ]
