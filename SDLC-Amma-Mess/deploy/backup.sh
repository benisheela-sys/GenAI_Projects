#!/bin/sh
# Runs inside the "backup" container. Commands: loop, now, check, restore <file>
set -eu
DIR=/backups
export PGHOST=db PGUSER=amma
FIGURES="SELECT (SELECT count(*) FROM customers) || ' customers, ' || (SELECT count(*) FROM orders) || ' orders, '
  || (SELECT count(*) FROM ledger) || ' money entries adding up to ' || (SELECT coalesce(sum(amount), 0) FROM ledger)"

backup() {
  file="$DIR/amma-$(date +%Y%m%d-%H%M%S).dump"
  # Write under another name first, so a broken backup never looks like a good one.
  pg_dump -Fc -f "$file.part" amma
  pg_restore -l "$file.part" > /dev/null
  chmod 600 "$file.part"
  mv "$file.part" "$file"
  rm -f "$DIR"/*.part
  ls -1 "$DIR"/amma-*.dump | sort -r | tail -n +31 | while read -r old; do rm -f "$old"; done   # keep 30
  echo "Backup saved: $(basename "$file")"
}

newest() { ls -1 "$DIR"/amma-*.dump 2>/dev/null | sort | tail -n 1; }

case "${1:-loop}" in
  loop)
    while true; do
      # Until 2:30 AM India time, which is 21:00 UTC.
      now=$(( $(date -u +%s) % 86400 ))
      sleep $(( (75600 - now + 86400 - 1) % 86400 + 1 ))
      backup || echo "BACKUP FAILED"
    done ;;
  now) backup ;;
  check)
    file=$(newest); [ -n "$file" ] || { echo "There is no backup yet."; exit 1; }
    dropdb --if-exists --force amma_check; createdb amma_check
    pg_restore --exit-on-error -d amma_check "$file"
    echo "In the backup $(basename "$file"): $(psql -Atc "$FIGURES" amma_check)"
    echo "In the app now: $(psql -Atc "$FIGURES" amma)"
    dropdb --force amma_check
    echo "The backup can be restored." ;;
  restore)
    file="$DIR/$(basename "${2:?Give the name of a backup file}")"
    [ -f "$file" ] || { echo "No such backup: $file"; ls "$DIR"; exit 1; }
    dropdb --if-exists --force amma_new; createdb amma_new
    pg_restore --exit-on-error -d amma_new "$file"
    old="amma_before_$(date +%Y%m%d_%H%M%S)"
    psql -q -d postgres -v ON_ERROR_STOP=1 -c "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = 'amma'" > /dev/null
    psql -q -d postgres -v ON_ERROR_STOP=1 -c "BEGIN" -c "ALTER DATABASE amma RENAME TO $old" -c "ALTER DATABASE amma_new RENAME TO amma" -c "COMMIT"
    echo "Restored: $(psql -Atc "$FIGURES" amma)"
    echo "The data from before is kept in the database $old." ;;
  *) echo "Use: loop, now, check or restore <file>"; exit 1 ;;
esac
