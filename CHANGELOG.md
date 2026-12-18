# Changelog

All notable changes to Rasid. Versions follow [Semantic Versioning](https://semver.org/).

## [Unreleased]

### Fixed
- The "new version available" notice could stay hidden for up to 12 hours: a failed check
  (no internet, slow GitHub, or no release yet) was remembered as long as a successful one.
  A failed check is now retried after 10 minutes, and the request waits up to 10 seconds.

### Removed
- Code nothing used any more: helpers and imports left from earlier versions, seven style
  and script files from the old report pages, and the `/cost-entry/` redirect (the data
  manager has been at `/data/` since 1.0.0).
- `.admin_panel_password_hash`, a file the pre-1.0 code generated locally that was committed
  by mistake. It belonged to a feature that no longer exists.

## [1.0.0] — 2026-12-17

First release of Rasid as a general product for any company. The earlier one-company
version is kept under the tag `v0-pzone`.

### Install and run
- One Windows installer (Arabic and English) for a server or an ordinary PC.
  - Rasid runs as a Windows service under a limited account (LocalService) and starts with Windows.
  - Optional embedded MariaDB 11.4, listening on this computer only. Or use an existing MySQL 8 / MariaDB 10.6+ database.
  - Updating installs over the old version: it takes a backup first, then applies migrations by itself. Uninstalling keeps the data.
- Setup wizard: language, database, first admin, company identity, access, summary.
- Access modes: this computer only, Tailscale (employees install nothing), or the company certificate (HTTPS, TLS 1.2+). The admin can change the mode later. A broken certificate falls back to this computer only.
- Desktop and phone app through the browser (PWA).
- `rasid.exe reset-password <user>` for an admin who is locked out.

### Data
- Works with any table. Composite primary keys are supported everywhere.
- Excel upload is all-or-nothing by default, with an explicit "valid rows only" choice. Failed rows come back with the reason and the Excel line.
- In an Excel update, an empty cell keeps the old value.
- No silent hard delete. Recoverable delete is turned on per table by the admin, after a full copy of the table.
- Undo checks whether someone changed the same rows since. Table edits detect changes made in between.
- New table from an Excel file: suggests types, the row identifier and links to existing tables, by name or by code. Creation is all-or-nothing.
- Lookup columns come from foreign keys automatically, and the admin can adjust them.

### Admin
- Admin panel at `/admin/`. Opening it asks for the admin's own password again, which stays valid for 15 minutes.
- Users with admin, editor or viewer roles and per-user table access. A password reset signs the user out everywhere.
- Report links of any type (Power BI or any site), shown inside Rasid. The admin chooses who sees each one.
- Company identity: name, logo, colours, and a sign-in background (image or video).
- Per-table change log through audit triggers, chosen by the admin.
- Backups: daily automatic, manual, before every update, and restore with a safety copy.
- A notice when a new version is published on GitHub.

### Security
- Every request is checked against the server-side session, and fails closed if the database can't answer.
- Wrong-password lockout applies to unknown devices only, so strangers can't lock the owner out.
- Nonce-based CSP, CSRF protection, and errors reported with a reference id instead of details.
- Formula-looking text in exported Excel files stays text.
- `X-Forwarded-For` is trusted only behind a proxy the admin declared.

### Under the hood
- Rasid's own tables use the `rasid_` prefix. Idempotent migrations run at start-up under a lock.
- Tests run against throwaway MySQL 8 and MariaDB 11.4 servers, with a guard that refuses any connection that leaves the machine. Browser tests run in Edge.
- Font: IBM Plex Sans Arabic. License: GPL v3.

[1.0.0]: https://github.com/ahmedsalah-analyst/rasid/releases/tag/v1.0.0
