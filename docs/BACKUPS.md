# Database backups

## Daily copy inside the app (works now, nothing to set up)

Every day, the first time the app is awake after 1:00 AM India time, it saves a compressed copy of every table
into its own `db_backups` table and keeps the newest 7. Render's free plan sleeps when nobody uses the app, so on
a quiet night the copy is taken the next time someone opens it.

The admin sees the copies under **Administration → Database copies**, can press **Back up now**, and can
**Download** any copy (`.jsonl.gz`) to keep on a computer or in Google Drive. Keep a downloaded copy outside Neon
now and then: the copies inside the app protect against mistakes in the app, not against losing the Neon account.

### Restoring an app copy

1. Make a new, empty database in Neon (for example `margadarsi_restore`).
2. `cd backend && DATABASE_URL=postgresql://…/margadarsi_restore alembic upgrade head`
3. `DATABASE_URL=postgresql://…/margadarsi_restore python3 scripts/restore_backup.py margadarsi-one-YYYY-MM-DD-HHMM.jsonl.gz`
   (it refuses to run on a database that already has users).
4. Check it, then point `DATABASE_URL` on Render at it.

## Optional off-site copy with GitHub Actions

A GitHub Actions job (`.github/workflows/nightly-backup.yml`) copies the whole
margadarsi_one database every night at 2:00 AM India time. Each copy is encrypted
before it is uploaded, and GitHub keeps the last 14 nights.

## One-time setup (school admin)

In GitHub, open the margadarsi-one repository → Settings → Secrets and variables →
Actions → New repository secret, and add:

| Name | Value |
| --- | --- |
| `DATABASE_URL` | The margadarsi_one connection string from Neon (Connect → copy). |
| `BACKUP_PASSPHRASE` | A long passphrase of your choice. Keep it safe: without it a copy cannot be opened. |

Then open Actions → "Nightly database backup" → Run workflow to take the first copy now.
Until both secrets exist, the job runs but skips the backup with a warning.

## Restoring a copy

1. Actions → Nightly database backup → pick a night → download the artifact and unzip it.
2. Decrypt:
   `openssl enc -d -aes-256-cbc -pbkdf2 -iter 200000 -in margadarsi-one-YYYY-MM-DD.dump.enc -out restore.dump -pass pass:'YOUR PASSPHRASE'`
3. Restore into a new, empty database first and check it:
   `pg_restore --no-owner --no-privileges -d "postgresql://…/margadarsi_restore" restore.dump`
4. Only when it looks right, point the app's `DATABASE_URL` on Render at the restored database.

Never restore over the live database without checking the copy first.
