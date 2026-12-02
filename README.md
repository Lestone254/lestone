# mandieka.co.ke

The website and client portal of Lestone Mandieka, a software developer in Kenya. Live at **[mandieka.co.ke](https://mandieka.co.ke)**.

Built with Django 6 and Tailwind CSS. It's three apps:

| App | What it does |
| --- | --- |
| `core` | Public site: home, projects, blog, services, contact form. Nightly backups (`backup_site`). |
| `admin_panel` | Private dashboard at `/admin-panel/` for blog posts, projects, profile and education, contact messages, leads, clients, agreements, invoices and reviews. Supports authenticator-app two-factor sign-in and locks out repeated failed logins. |
| `clients` | Client portal at `/client/`: proposals, e-signed agreements, milestones with approval, invoices paid through Paystack, change requests, shared files, project intake form, reviews. A daily job sends reminders (`client_reminders`). |

## Run it locally

```bash
python -m venv venv && source venv/bin/activate
pip install -r requirements.txt
python manage.py migrate
python manage.py createsuperuser
python manage.py tailwind install   # once, needs Node.js
python manage.py tailwind dev       # runs Django and the Tailwind watcher together
```

Open http://127.0.0.1:8000. The panel is at `/admin-panel/` and the client portal at `/client/`.

Run the tests with `python manage.py test`.

## Settings

Everything secret comes from environment variables:

| Variable | Purpose |
| --- | --- |
| `DJANGO_SECRET_KEY` | Required when `DJANGO_DEBUG=0` |
| `DJANGO_DEBUG` | `1` locally, `0` in production |
| `SITE_URL` | Full address used in emails, e.g. `https://mandieka.co.ke` |
| `EMAIL_HOST`, `EMAIL_PORT` | Outgoing mail server |
| `PAYSTACK_PUBLIC_KEY`, `PAYSTACK_SECRET_KEY` | Online invoice payments |
| `MILESTONE_AUTO_APPROVE_DAYS` | Days before a delivered milestone approves itself (default 7) |
| `BACKUP_DIR` | Where `backup_site` writes archives |

Uploaded client files go to `private_media/`, which is never served publicly; downloads go through a permission check.

## Deploying

Production runs on cPanel (Passenger, `passenger_wsgi.py`) from the `deploy/mandieka-cpanel` branch. On the server:

```bash
~/my_portofolio/deploy.sh
```

It backs up the site, pulls, runs the tests, migrates, collects static files and restarts the app, and rolls back if any step fails.

Cron runs `client_reminders` every morning and `backup_site` every night.
