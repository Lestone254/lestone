#!/usr/bin/env bash
# Deploy the live site from GitHub. Run in the cPanel Terminal:  ~/my_portofolio/deploy.sh
#
# It backs up first, pulls the deploy branch (fast-forward only), runs the tests against
# the new code, migrates, collects static files and restarts Passenger. If any step fails
# the code goes back to the commit it started from (run migrate by hand if one had applied).
#
# New packages aren't installed automatically (requirements.txt is a local dev freeze):
#   ~/virtualenv/my_portofolio/3.13/bin/pip install <package>
#
# Cron lines (crontab -e) for the daily jobs:
#   0 8 * * * cd /home2/mandieka/my_portofolio && DJANGO_DEBUG=0 /home2/mandieka/virtualenv/my_portofolio/3.13/bin/python manage.py client_reminders >> /home2/mandieka/client-reminders.log 2>&1
#   30 2 * * * cd /home2/mandieka/my_portofolio && DJANGO_DEBUG=0 /home2/mandieka/virtualenv/my_portofolio/3.13/bin/python manage.py backup_site >> /home2/mandieka/backups.log 2>&1
set -euo pipefail

APP=/home2/mandieka/my_portofolio
PY=/home2/mandieka/virtualenv/my_portofolio/3.13/bin/python
BRANCH=deploy/mandieka-cpanel
export DJANGO_DEBUG=0

cd "$APP"
if [ -n "$(git status --porcelain --untracked-files=no)" ]; then
    echo "The server has uncommitted changes to tracked files; commit them locally instead:" >&2
    git status --short --untracked-files=no >&2
    exit 1
fi

OLD=$(git rev-parse HEAD)
echo "== Backing up"
"$PY" manage.py backup_site --no-email

echo "== Pulling $BRANCH"
git fetch --quiet origin "$BRANCH"
git merge --ff-only --quiet "origin/$BRANCH"
NEW=$(git rev-parse HEAD)
if [ "$OLD" = "$NEW" ]; then
    echo "Already up to date at ${NEW:0:7}."
    exit 0
fi
git log --oneline "$OLD..$NEW"
rollback() {
    git reset --hard --quiet "$OLD"
    echo "!! Deploy failed; the code is back at ${OLD:0:7} and the app wasn't restarted." >&2
}
trap rollback ERR

echo "== Testing"
"$PY" manage.py test core admin_panel clients 2>&1 | tail -3

echo "== Migrating and collecting static files"
"$PY" manage.py migrate --no-input | tail -3
"$PY" manage.py collectstatic --no-input | tail -1
"$PY" manage.py check --deploy --fail-level ERROR | tail -1

trap - ERR
touch tmp/restart.txt
echo "== Live at ${NEW:0:7} (was ${OLD:0:7}). Undo with: git reset --hard $OLD && touch tmp/restart.txt"
