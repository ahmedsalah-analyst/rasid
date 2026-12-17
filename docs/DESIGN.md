# Rasid — technical design

How Rasid is built, and why. This is for people changing the code. The user guide is
[DELIL.md](DELIL.md) (Arabic), and the day-to-day rules for contributors are in
[CLAUDE.md](../CLAUDE.md).

## 1. Shape of the system

```
browser / PWA ──HTTP(S)──▶ rasid.exe serve ──▶ Flask app ──SQLAlchemy/PyMySQL──▶ MySQL 8 / MariaDB 10.6+
                              │                   │
                              │                   └─ C:\ProgramData\Rasid  (config.json, secret key,
                              │                       logs, backups, tls\, embedded mariadb\)
                              └─ waitress (http, 127.0.0.1)  or  cheroot + TLS (company certificate)
```

- **One installation is one company.** Rasid works on the company's own tables, which it does not own. Its own tables all start with `rasid_`.
- **Server rendered shell, plain JavaScript.** Each area (home, data manager, admin, report, setup) is a static page with its own JS. The home page hosts the others in iframes. There is no build step, and every asset is local: no CDN.
- **Windows service.** The installer runs `rasid.exe serve` through WinSW as the `Rasid` service. The optional embedded MariaDB runs as `RasidDB`. Both run under `LocalService`.

## 2. Code map

| Module | Responsibility |
|---|---|
| `settings.py` | Data folder (`RASID_DATA_DIR`, `%ProgramData%\Rasid` when frozen, `./instance` from source). Connection settings: `RASID_DB_*` env vars override `config.json`. App settings are kept as key → JSON rows in `rasid_settings`, with defaults and a 30 s cache. |
| `db_conn.py` | One engine per connection setting. Every connection gets a strict `sql_mode`, and the audit "who" variables are reset when a connection is checked out. Table metadata (`table_info`) raises `MetadataError` instead of guessing. Holds the Excel engine: upload, update and soft delete, each with `mode="all"\|"valid_only"`. |
| `migrate.py` + `migrations/NNNN_*.py` | Rasid's own schema. Each step has `up(conn)` and is idempotent. Steps are applied at start-up under `GET_LOCK`. Also holds `create_admin` and `reset_password`. |
| `core.py` | Constants, the rate limiter, decorators (`login_required`, `admin_required` with re-auth), security headers and nonce CSP, versioned asset URLs, `server_error` (reference id to the user, details to the log), and `write_excel` (formula-looking text stays text). |
| `auth.py`, `account.py`, `config.py` | Sign-in, sessions checked against the DB on every request (fail closed), the device-trust cookie, notifications and the home summary. |
| `data_entry/` | The data manager API (`/data/`, `/api/...`): uploads, rows, table edit with optimistic conflict checks, review, undo, reference lists. |
| `admin_panel/` | `/admin/api/...`: users, audit, trash, protection, branding, reports, backups, access mode, new table. |
| `lookups.py` | Lookup columns, derived from foreign keys plus admin overrides. The label column is the first text column of the referenced table. |
| `table_builder.py` | New table from Excel: type, key and link suggestions, then create and upload. |
| `audit_setup.py` | Per-table audit triggers. Trigger names are hashed: `rasid_a<sha1>_ins/upd/del`. |
| `backup.py` | Plain gzip SQL backups (`-- rasid:end` delimited statements): Rasid's tables, or the whole embedded DB. Includes the daily backup loop and a safety copy before restore. |
| `report_links.py`, `updates.py`, `version.py` | Report links with per-role and per-user audiences, the GitHub release check, and the single version number. |
| `setup_wizard.py` | `/setup/`: local requests only, plus a one-time token in `<data>/setup_token`. Until setup is done, everything else redirects to it. |
| `access.py`, `serve.py` | Access modes and how the server listens (§6). |
| `rasid_cli.py`, `win_install.py`, `installer/` | `rasid.exe` and the installer steps (§7). |

## 3. Data safety rules

These are the product's promises. Each has regression tests.

1. **Composite keys everywhere.** A row is identified by every primary-key column (`key_where`, `key_of`). Nothing assumes an `id` column.
2. **Excel upload is all-or-nothing by default.** "Valid rows only" is an explicit choice. Failed rows come back with a reason and the Excel line number.
3. **In an update, an empty cell keeps the old value.** Clearing a value is an explicit edit, never a side effect of a blank cell.
4. **No silent hard delete.** Excel delete needs recoverable delete (`is_deleted`) on the table. Turning that on adds the column only after a full copy of the table (`rasid_bak_<hash>_<ts>`) and the admin's confirmation.
5. **Undo checks for conflicts.** Undo refuses when someone changed the same rows afterwards. Table edits send the original values, and a change in between returns 409.
6. **New tables are all-or-nothing too.** If any row fails, the freshly created table is dropped.
7. **Strict SQL mode** on every connection, so the database refuses bad values instead of truncating them.

## 4. Security model

- **Sessions.** The Flask session cookie is checked on every API request against `rasid_sessions` (revoked flag) and `rasid_users.session_version`. Role and allowed tables are re-read from the DB on each request. If the DB can't answer, the request fails with 503. Idle limit is 30 min, absolute limit 12 h.
- **Lockout.** Wrong passwords lock the account only for unknown devices. A signed device cookie (`rasid_dev`) marks devices that signed in before, so a stranger can't lock the owner out. There is also a global rate limit.
- **Admin panel.** It requires an admin account and re-entering the account's own password. The confirmation slides for 15 minutes. Self-demotion and removing the last admin are refused.
- **CSRF** uses a double-submit token. **CSP** is nonce based with no inline scripts. Report pages add a per-page `frame-src` for their own origin.
- **Proxy headers.** `X-Forwarded-For` is trusted only with `RASID_TRUST_PROXY=1` (Tailscale mode), and then only the last hop.
- **Files.** Uploaded images and videos are checked by their first bytes. Backup names match a strict pattern. The data folder is readable only by SYSTEM, Administrators and LocalService. The embedded DB's root password is readable by administrators only.
- **Tests never leave the machine.** The test network guard refuses any non-local connection or DNS lookup.

## 5. Front end

- **Pages:** `frontend/home`, `data-entry` (the data manager), `admin`, `report`, `setup`. Shared pieces live in `frontend/shared`: `tokens.css`, the `pz-*` components, `csrf.js`, `i18n.js`, `access-choice.js`.
- **Languages.** Arabic (RTL) and English. The choice is stored in `localStorage["pz_lang"]`, and the default comes from the `default_lang` setting.
- **Look.** Light and dark themes come from `tokens.css` variables. The font is IBM Plex Sans Arabic, bundled with its OFL licence. The default identity is a «ر» inside a radar arc in modern blue. Companies override the name, colours, logo and sign-in background in the admin panel (served through `brand.js`).
- **PWA.** `manifest.webmanifest` and `service-worker.js` make Rasid installable on desktop and phone from the browser. There are no separate native apps.

## 6. Access modes

`config.json → access_mode` decides how `serve.py` listens. The value is in the file because it is needed before the database is reachable.

| Mode | Listens on | `FLASK_HTTPS` | `RASID_TRUST_PROXY` |
|---|---|---|---|
| `local` | waitress, `127.0.0.1:<port>` (5000) | 0 | 0 |
| `tailscale` | waitress, `127.0.0.1:<port>`, with Tailscale Serve/Funnel in front | 1 | 1 |
| `certificate` | cheroot + TLS ≥ 1.2, `0.0.0.0:<https_port>` (443) | 1 | 0 |

- **Restart on change.** The wizard and the admin's Access card save the mode. Inside the service (`RASID_SERVICE=1`), the process then exits with code 75, and the service restarts it on the new address.
- **Broken certificate.** The files are checked as the service account before saving. A certificate that later fails to load falls back to `local`, so the admin is never locked out.

## 7. Installer

- **Build.** `installer/build.py` runs PyInstaller (`rasid.spec`: `rasid.exe` console and `rasid-open.exe` windowless). It adds WinSW 2.12.0 (SHA-256 checked) and the smallest MariaDB 11.4 file set (~38 MB), then runs Inno Setup (`rasid.iss`, Arabic and English).
- **`rasid.exe install`.** Locks the data folder down with SIDs (they work on localized Windows). With the embedded option, it initialises MariaDB, registers `RasidDB`, and creates the `rasid` database and user. An existing data folder is never overwritten. It then registers the WinSW service, adds the firewall rule (local subnet, domain/private, `rasid.exe` only), writes the setup token, waits until Rasid answers and returns the URL to open.
- **Update.** The old `rasid.exe pre-upgrade` takes a `-upgrade` backup (the installer asks if it fails), then `stop-services`. The old `_internal` folder is removed, files are copied, and `install` runs again. Migrations apply at start-up.
- **Uninstall.** Removes the services and the firewall rule and keeps `C:\ProgramData\Rasid`.

## 8. Tests

- `pytest` starts a throwaway MySQL 8 (or MariaDB with `RASID_TEST_DB=mariadb`) on a random local port, loads `tests/fixtures/demo_schema.sql`, and runs the app against it.
- Browser tests (`E2E=1 pytest tests/e2e`) drive the installed Edge through Playwright.
- The suite runs on MySQL 8.0 and MariaDB 11.4. See [tests/README.md](../tests/README.md).
