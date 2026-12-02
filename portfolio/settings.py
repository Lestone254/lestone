import os
import sys
from pathlib import Path

# Build paths inside the project like this: BASE_DIR / 'subdir'.
BASE_DIR = Path(__file__).resolve().parent.parent


# Quick-start development settings - unsuitable for production
# See https://docs.djangoproject.com/en/6.0/howto/deployment/checklist/

# SECURITY WARNING: keep the secret key used in production secret!
# Production sets DJANGO_SECRET_KEY (see passenger_wsgi.py); the fallback is for local development only.
SECRET_KEY = os.environ.get('DJANGO_SECRET_KEY',
                            'django-insecure-uqp-33pv%t2iz(ea_1#t=!-bk+actjhty7h)eou-*2gvi(+mw$')

# SECURITY WARNING: don't run with debug turned on in production!
# On by default for local runserver; passenger_wsgi.py turns it off on the live site.
DEBUG = os.environ.get('DJANGO_DEBUG', '1') == '1'

ALLOWED_HOSTS = [
    "mandieka.co.ke",
    "www.mandieka.co.ke",
    "lestone-production.up.railway.app",
    "127.0.0.1",
    "localhost",
]


# Application definition

INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',

    'django.contrib.humanize',

    #     My Apps
    'tailwind',
    'theme',
    'core',
    'admin_panel',
    'clients',
]

TAILWIND_APP_NAME = "theme"

if DEBUG:
    # Add django_browser_reload only in DEBUG mode
    INSTALLED_APPS += ["django_browser_reload"]

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    # Whitenoise
    'whitenoise.middleware.WhiteNoiseMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

if DEBUG:
    # Add django_browser_reload middleware only in DEBUG mode
    MIDDLEWARE += [
        "django_browser_reload.middleware.BrowserReloadMiddleware",
    ]

ROOT_URLCONF = 'portfolio.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
                'admin_panel.context_processors.panel',
                'clients.context_processors.portal',
            ],
        },
    },
]

WSGI_APPLICATION = 'portfolio.wsgi.application'


# Database
# https://docs.djangoproject.com/en/6.0/ref/settings/#databases

DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.sqlite3',
        'NAME': BASE_DIR / 'db.sqlite3',
    }
}


# Password validation
# https://docs.djangoproject.com/en/6.0/ref/settings/#auth-password-validators

AUTH_PASSWORD_VALIDATORS = [
    {
        'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator',
    },
]


# Internationalization
# https://docs.djangoproject.com/en/6.0/topics/i18n/

LANGUAGE_CODE = 'en-us'

TIME_ZONE = 'Africa/Nairobi'

USE_I18N = True

USE_TZ = True


# Static files (CSS, JavaScript, Images)
# https://docs.djangoproject.com/en/5.2/howto/static-files/

STATIC_URL = '/static/'  # URL to use when referring to static files
STATICFILES_DIRS = [     # Directory where Django will look for additional static files
    BASE_DIR / "static",
]
STATIC_ROOT = BASE_DIR / "staticfiles"  # Directory where collectstatic will collect static files for production

# Media files (user-uploaded content)
MEDIA_URL = '/media/'  # URL to use when referring to media files
# MEDIA_URL = 'https://unmodern-merri-irretraceably.ngrok-free.dev/media/'
MEDIA_ROOT = BASE_DIR / 'media'  # Directory where media files are stored
# Client project files: never served directly, only through the portal's permission-checked view.
PRIVATE_MEDIA_ROOT = BASE_DIR / 'private_media'
CLIENT_FILE_MAX_MB = 25
# A milestone sent for sign-off counts as approved after this many days without a
# reply, as the service agreement says. 0 turns that off.
MILESTONE_AUTO_APPROVE_DAYS = int(os.environ.get('MILESTONE_AUTO_APPROVE_DAYS', '7'))

# Whitenoise settings for serving static files in production
# (STATICFILES_STORAGE was removed in Django 5.1; STORAGES replaces it)
STORAGES = {
    'default': {'BACKEND': 'django.core.files.storage.FileSystemStorage'},
    'staticfiles': {'BACKEND': 'whitenoise.storage.CompressedManifestStaticFilesStorage'},
}

# Tests don't run collectstatic, so they can't use the hashed manifest.
if 'test' in sys.argv:
    STORAGES['staticfiles'] = {'BACKEND': 'django.contrib.staticfiles.storage.StaticFilesStorage'}

LOGIN_URL = 'admin_panel:login'

CSRF_TRUSTED_ORIGINS = ['https://mandieka.co.ke', 'https://www.mandieka.co.ke']
if not DEBUG:
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    # Browsers remember to use HTTPS only. Subdomains (cPanel, webmail) are left out on purpose.
    SECURE_HSTS_SECONDS = 365 * 24 * 3600
# LiteSpeed already redirects http:// to https:// before Django sees the request.
SILENCED_SYSTEM_CHECKS = ['security.W008']

# Email: the contact form sends to CONTACT_EMAIL. On cPanel the local mail
# server accepts mail on localhost:25; locally it is printed to the console.
CONTACT_EMAIL = 'lestone@mandieka.co.ke'
# Unhandled errors on the live site (DEBUG off) are emailed here with the traceback.
ADMINS = [CONTACT_EMAIL]
DEFAULT_FROM_EMAIL = 'Lestone Mandieka <lestone@mandieka.co.ke>'
SERVER_EMAIL = DEFAULT_FROM_EMAIL
if DEBUG:
    EMAIL_BACKEND = 'django.core.mail.backends.console.EmailBackend'
else:
    EMAIL_HOST = os.environ.get('EMAIL_HOST', 'localhost')
    EMAIL_PORT = int(os.environ.get('EMAIL_PORT', '25'))
    EMAIL_TIMEOUT = 15

# Client invites use password-reset tokens; give clients a week to accept.
PASSWORD_RESET_TIMEOUT = 7 * 24 * 3600

# Client payments. Online payment (card / M-Pesa through Paystack) switches on once both keys
# are set in the app's environment variables in cPanel; until then invoices show PAYMENT_INSTRUCTIONS.
PAYSTACK_SECRET_KEY = os.environ.get('PAYSTACK_SECRET_KEY', '')
PAYSTACK_PUBLIC_KEY = os.environ.get('PAYSTACK_PUBLIC_KEY', '')
PAYMENT_INSTRUCTIONS = os.environ.get(
    'PAYMENT_INSTRUCTIONS',
    'To pay by M-Pesa or bank transfer, email lestone@mandieka.co.ke for the payment details '
    'and quote the invoice number.',
)
SITE_URL = os.environ.get('SITE_URL', 'https://mandieka.co.ke')  # for links in emails sent without a request
BUSINESS_NAME = 'Lestone Mandieka'
BUSINESS_LOCATION = 'Nairobi, Kenya'

# Nightly `manage.py backup_site`: copies kept on the server, and emailed to CONTACT_EMAIL
# when the archive is small enough to attach.
BACKUP_DIR = Path(os.environ.get('BACKUP_DIR', BASE_DIR.parent / 'backups' / 'my_portofolio'))
BACKUP_KEEP_DAYS = 14
BACKUP_EMAIL_MAX_MB = 15

LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'handlers': {'console': {'class': 'logging.StreamHandler'}},
    'loggers': {
        'core': {'handlers': ['console'], 'level': 'INFO'},
        'clients': {'handlers': ['console'], 'level': 'INFO'},
    },
}
