# Personal Stuff Manager

A small Windows-friendly desktop app for personal daily work: finances, subscriptions, and people contacts.

## Features

### Finance
- **Overview** — total income, total outcome, and balance, plus recent transactions
- **By month** — income, outcome, and balance for each month
- **Transactions** — add, edit, and delete received/spent entries with objective, amount, date, and note
- **Subscriptions** — track app subscriptions (name, email, card, subscribed date, next due date, price, billing period: weekly / monthly / quarterly / yearly) and see average monthly spend / dues by month. Past due dates roll forward to the next billing date automatically (no transactions are recorded).

### People
- **Contacts** — clients and collaborators with name, address, email, phone, LinkedIn, Discord, Telegram, and other links/notes
- **Documents** — attach files to a contact, open them later, or remove them

## Local data

Everything stays on your machine:

- Database: `~/.personal_stuff_manager/finance.db`
  - Windows: `%USERPROFILE%\.personal_stuff_manager\finance.db`
- Attachments: `~/.personal_stuff_manager/attachments\`

The database schema is versioned and upgraded automatically on startup
(see `app/migrations.py`). Before an upgrade, a backup is saved next to the
database as `finance.db.v<old version>.bak`. To change the schema, append a
new migration function to `MIGRATIONS`; never edit an existing one.

The subscription card field never stores a full card number: anything that
looks like one is saved as `••` plus the last 4 digits. The upgrade to schema
v4 masks numbers already stored, but `.bak` files from before that upgrade
(`finance.db.v0.bak` … `finance.db.v3.bak`) still contain the old values —
delete them once you're happy with the upgrade.

## Requirements

- Windows 10/11 for the packaged `.exe`
- Or Python 3.10+ to run from source (Windows/macOS/Linux)

## Run the Windows EXE

Download or clone the repo, then double-click:

```text
bin\PersonalStuffManager.exe
```

No Python install is required for the `.exe`.

## Run from source

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python main.py
```

On macOS/Linux:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python main.py
```

## Run tests

```bash
pip install -r requirements-dev.txt
pytest
```

Tests also run in CI (`.github/workflows/tests.yml`) on Ubuntu and Windows,
and the EXE build runs them before packaging.

## Rebuild the EXE

On Windows (or via GitHub Actions on `main`):

```bash
pip install -r requirements.txt pyinstaller
pyinstaller --noconfirm PersonalStuffManager.spec
```

The binary is written to `dist\PersonalStuffManager.exe` (and committed under `bin\` by CI).

## Tips

- Use **Ctrl+S** to save the form you're on (transaction, subscription, or contact)
- Use **Ctrl+N** to jump to the Transactions form
- Use **Ctrl+Shift+N** to open Contacts
- Use **Ctrl+1** … **Ctrl+5** to switch between Overview, By month, Transactions, Subscriptions, and Contacts
- Dates use `YYYY-MM-DD` (today is filled in by default)
- Filter transactions by year, month, and type
- Filter subscriptions by due year/month or search app/email/card
- Search contacts by name, email, phone, or social handles

## Daily commit gardener

A scheduled GitHub Action (`.github/workflows/daily-commits.yml`) runs `scripts/daily_commits.py` once a day.

- **1–2 rest days** each week (deterministic from the ISO week)
- **3–30 commits** on work days (count unique per calendar day)
- Only edits files under `activity/`

Schedule: `17 14 * * *` UTC. Manual run: **Actions → Daily commits → Run workflow**.

Commits are authored as `bitlovely <194095414+bitlovely@users.noreply.github.com>` so they count on your GitHub contribution graph (keep that noreply address enabled in GitHub → Settings → Emails).

```bash
python3 scripts/daily_commits.py --dry-run
```

