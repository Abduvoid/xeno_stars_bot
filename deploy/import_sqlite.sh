#!/bin/sh
# One-time move of the laptop's data (SQLite + receipts) into the server's Postgres, then go live.
#
# Before running: stop everything on the laptop (scripts\stop_local.ps1) so no deposit or order is
# written there afterwards, then copy backend\db.sqlite3 and backend\media\ to the server:
#   scp backend/db.sqlite3 root@46.62.145.131:/opt/xeno-stars/import/
#   scp -r backend/media   root@46.62.145.131:/opt/xeno-stars/import/
#
#   cd /opt/xeno-stars && sh deploy/import_sqlite.sh import/db.sqlite3 import/media
#   (IMPORT_ONLY=1 in front: load and compare, but leave the bot and worker off)
#
# Primary keys are kept (no --natural-primary), so ids stored outside foreign keys stay valid.
# loaddata writes rows with save_base(raw=True): the ledger's immutability guard is not triggered,
# and it resets the Postgres sequences itself. Whatever was in the server database is replaced.
set -eu
cd "$(dirname "$0")/.."
SQLITE=$(realpath "${1:?usage: import_sqlite.sh path/to/db.sqlite3 [path/to/media]}")
MEDIA=${2:-}
DIR=$(dirname "$SQLITE")
NAME=$(basename "$SQLITE")
C="docker compose -f deploy/docker-compose.server.yml"

COUNT='import os, django; os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings"); django.setup()
from django.apps import apps
for m in sorted(apps.get_models(), key=lambda m: m._meta.label):
    if m._meta.app_label not in ("contenttypes", "auth", "sessions", "admin") or m._meta.label == "admin.LogEntry":
        print(m._meta.label, m._base_manager.count())'

echo "== 1/5 stopping writers"
$C --profile live --profile cardxabar stop xeno-bot xeno-worker xeno-cardxabar xeno-backend
$C up -d xeno-db

echo "== 2/5 dumping SQLite (on a copy migrated to the current code)"
cp "$SQLITE" "$DIR/.work.sqlite3"
$C run --rm --no-deps -v "$DIR:/import" -e DATABASE_URL=sqlite:////import/.work.sqlite3 xeno-backend sh -c "
  python manage.py migrate --noinput >/dev/null &&
  python manage.py dumpdata --natural-foreign -e contenttypes -e auth.permission -e sessions -o /import/data.json &&
  python -c '$COUNT' > /import/counts.sqlite.txt"

echo "== 3/5 loading into Postgres (current contents saved to backups/ first)"
mkdir -p backups
SNAP="backups/before-import-$(date +%Y%m%d-%H%M%S).dump"
$C exec -T xeno-db sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc' > "$SNAP"
echo "saved $SNAP ($(du -h "$SNAP" | cut -f1))"
$C run --rm --no-deps -v "$DIR:/import" xeno-backend sh -c "
  python manage.py migrate --noinput >/dev/null &&
  python manage.py flush --noinput &&
  python manage.py loaddata /import/data.json &&
  python -c '$COUNT' > /import/counts.postgres.txt"

echo "== 4/5 comparing row counts"
if diff "$DIR/counts.sqlite.txt" "$DIR/counts.postgres.txt"; then
  echo "all $(wc -l < "$DIR/counts.sqlite.txt") tables match"
else
  echo "ROW COUNTS DIFFER: not going live. The laptop data is untouched; fix and run again." >&2
  exit 1
fi

if [ -n "$MEDIA" ]; then
  echo "== media: copying receipts and proofs"
  $C run --rm --no-deps -v "$(realpath "$MEDIA"):/src:ro" xeno-backend sh -c "cp -a /src/. /app/media/ && find /app/media -type f | wc -l"
fi

rm -f "$DIR/.work.sqlite3"
if [ "${IMPORT_ONLY:-0}" = 1 ]; then   # rehearsal: data in, bot stays off
  $C up -d xeno-backend
  exit 0
fi
echo "== 5/5 going live: backend, worker, bot"
$C --profile live up -d
$C --profile live ps
