# The Windows installer

`dist\Rasid-Setup-<version>.exe` is a single installer for a server or an ordinary PC. It needs
administrator rights. It installs Rasid as a Windows service and can also install the database
that comes with Rasid (MariaDB 11.4).

## Building it

1. Install Inno Setup 6 (https://jrsoftware.org/isinfo.php).
2. Put these in `.tools\` (git ignores this folder):
   - `mariadb-11.4.5-winx64\` — the official MariaDB 11.4.5 ZIP for Windows x64, extracted.
   - `WinSW.NET461.exe` — WinSW 2.12.0 from https://github.com/winsw/winsw/releases/tag/v2.12.0.
     The build checks its SHA-256.
3. Run:

```
.venv\Scripts\python -m pip install -r requirements-build.txt
.venv\Scripts\python installer\build.py              # build\stage + dist\Rasid-Setup-<version>.exe
.venv\Scripts\python installer\build.py --no-setup   # only build\stage (rasid.exe, no Inno Setup)
```

The version comes from `version.py`.

## What gets installed

| Where | What |
|---|---|
| `C:\Program Files\Rasid\rasid.exe` | the program (`serve`, `install`, `pre-upgrade`, `stop-services`, `uninstall`, `setup-url`, `open`, `version`) |
| `C:\Program Files\Rasid\rasid-open.exe` | the Start-menu shortcut: opens Rasid in the browser |
| `C:\Program Files\Rasid\service\` | WinSW, which runs `rasid.exe serve` as the **Rasid** service |
| `C:\Program Files\Rasid\mariadb\` | the smallest MariaDB set that runs the embedded database (≈38 MB) |
| `C:\ProgramData\Rasid\` | **data**: `config.json`, secret key, logs, backups, `mariadb\` (database files), `tls\` |

- **Accounts:** both services (**Rasid** and **RasidDB**) run as `LocalService`, not as SYSTEM.
- **Data folder access:** `C:\ProgramData\Rasid` is open only to SYSTEM, Administrators and LocalService. Ordinary users can read only `public\url.txt`, the address for the shortcut.
- **Embedded database:**
  - It listens on `127.0.0.1` only, on port 3307 or the next free port.
  - Its root password is in `C:\ProgramData\Rasid\mariadb-root.txt`, which only administrators can read.
  - Rasid connects as the `rasid` user, which can use only the `rasid` database.
- **Firewall:** the rule `Rasid-HTTPS` allows TCP 443 from the local subnet, on domain and private networks only, for `rasid.exe` only. It matters only in company-certificate mode. In the other two modes Rasid listens on `127.0.0.1`.

## Access modes

The admin picks the mode in the setup wizard. It is saved in `config.json`:

| Mode | Rasid listens on | Notes |
|---|---|---|
| This computer only | `http://127.0.0.1:5000` | (or the first free port after 5000) |
| Tailscale | `http://127.0.0.1:5000` | Tailscale Serve/Funnel adds HTTPS in front. Cookies are Secure, and Rasid trusts X-Forwarded-For from the local proxy. |
| Company certificate | `https://<computer name>:443` | Uses the company's PEM certificate and key. Put them in `C:\ProgramData\Rasid\tls\` so the service can read them. TLS 1.2 or newer. |

- When the mode changes, Rasid exits with code 75, and the service starts it again on the new address.
- If the certificate can't be loaded, Rasid serves on this computer only and logs the reason. A broken certificate never locks the admin out.

## Updating

Run the new installer over the old version. It does these steps in order:

1. The old `rasid.exe pre-upgrade` takes a backup named `...-upgrade.sql.gz`. If the backup fails, the installer asks before it continues.
2. `stop-services` stops Rasid and its database.
3. The new files are copied. The old `_internal` folder is removed first, so two versions are never mixed.
4. `rasid.exe install` registers the services again and starts them.
5. Rasid applies any new migrations when it starts.

## Removing

Uninstalling removes the services and the firewall rule. The data in `C:\ProgramData\Rasid` stays: the company's data, backups and embedded database. The installer says where it is.

## Checking a real install (by hand, on a test PC or VM)

1. Install with the embedded-database option ticked.
   - The browser opens the setup wizard by itself.
   - In `services.msc`, Rasid and RasidDB are Running and Automatic, and log on as Local Service.
2. Finish the wizard with the embedded database, then sign in.
3. Restart the PC. Rasid answers again with no one signed in to Windows.
4. Install the same installer again (this is an update).
   - A `-upgrade` backup appears under `C:\ProgramData\Rasid\backups`.
   - The data is still there.
5. Uninstall.
   - Both services and the `Rasid-HTTPS` firewall rule are gone.
   - `C:\ProgramData\Rasid` is still there.
6. Install again. Rasid finds the existing embedded database and keeps it.

The install log is `C:\ProgramData\Rasid\logs\install.log`.
