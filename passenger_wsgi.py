"""Entry point for the live site (cPanel Python app, Passenger).

DJANGO_SECRET_KEY comes from the app's environment variables in cPanel's "Setup Python App";
DEBUG is off here, so local `runserver` keeps its own defaults."""
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'portfolio.settings')
os.environ.setdefault('DJANGO_DEBUG', '0')

from django.core.wsgi import get_wsgi_application  # noqa: E402

application = get_wsgi_application()
