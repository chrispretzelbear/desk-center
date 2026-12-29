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

### App
- **Password** — optionally lock the app with a password (none by default). Set, change, or remove it under **App → Password**; the app then asks for it at startup.
- **Database** — see where your data is stored, open a database file you already have, create a new one, or move your data to another folder (e.g. a synced or backup drive). The app remembers your choice.

## Local data

Everything stays on your machine. By default:

- Database: `~/.personal_stuff_manager/finance.db`
  - Windows: `%USERPROFILE%\.personal_stuff_manager\finance.db`
- Attachments: `~/.personal_stuff_manager/attachments\`

You can keep the database anywhere: use **App → Database** to open an existing
database file, create a new one, or move the current data (database plus
attachments) to a new place. Attachments always live next to the database: in
`attachments` for a file named `finance.db`, otherwise in `<name>_attachments`
(e.g. `work.db` → `work_attachments`). Moving makes a copy and leaves the
original where it was, and switching never deletes anything.

The chosen location is remembered in `~/.personal_stuff_manager/config.json`.
Delete that file to go back to the default database. If the chosen database is
missing at startup (for example, a USB drive that isn't plugged in), the app
asks whether to open the default one instead.

The database schema is versioned and upgraded automatically on startup
(see `app/migrations.py`). Before an upgrade, a backup is saved next to the
database as `finance.db.v<old version>.bak`. To change the schema, append a
new migration function to `MIGRATIONS`; never edit an existing one.

The subscription card field never stores a full card number: anything that
looks like one is saved as `••` plus the last 4 digits. The upgrade to schema
v4 masks numbers already stored, but `.bak` files from before that upgrade
(`finance.db.v0.bak` … `finance.db.v3.bak`) still contain the old values —
delete them once you're happy with the upgrade.

## App password

The password is a **lock screen, not encryption**: it keeps people out of the
app, but `finance.db` and the attachments stay readable to anyone with access
to your user folder. Only a salted scrypt hash of the password is stored.

Each database has its own password; it travels with the file when you open
it elsewhere or move it. The lock screen also has **Open another database…**,
so a forgotten password never locks you out of your other databases.

Forgot it? Close the app and delete the stored hash, then the app opens
without a password (this is for the default location; point `db` at your
file if you moved it):

```bash
python -c "import sqlite3, pathlib; db = pathlib.Path.home() / '.personal_stuff_manager' / 'finance.db'; c = sqlite3.connect(db); c.execute(\"DELETE FROM settings WHERE key = 'password_hash'\"); c.commit()"
```

(Or run `DELETE FROM settings WHERE key = 'password_hash';` in any SQLite tool, such as DB Browser for SQLite.)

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
- Use **Ctrl+1** … **Ctrl+7** to switch between Overview, By month, Transactions, Subscriptions, Contacts, Password, and Database
- Dates use `YYYY-MM-DD` (today is filled in by default)
- Filter transactions by year, month, and type
- Filter subscriptions by due year/month or search app/email/card
- Search contacts by name, email, phone, or social handles
