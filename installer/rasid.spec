# PyInstaller spec for rasid.exe — built by installer/build.py (one folder, console program:
# the Windows service stops it with Ctrl+C, and the installer reads its exit codes).
import os
from pathlib import Path

REPO = Path(SPECPATH).resolve().parent
ICON = os.environ.get("RASID_ICON")

datas = [
    (str(REPO / "frontend"), "frontend"),
    (str(REPO / "index.html"), "."),
    (str(REPO / "manifest.webmanifest"), "."),
    (str(REPO / "service-worker.js"), "."),
    (str(REPO / "LICENSE"), "."),
]
# migrations are loaded from their .py files at start-up
datas += [(str(p), "migrations") for p in sorted((REPO / "migrations").glob("[0-9][0-9][0-9][0-9]_*.py"))]

EXCLUDES = ["tkinter", "matplotlib", "IPython", "pytest", "playwright", "PIL", "pyarrow",
            "scipy", "numexpr", "bottleneck", "sqlalchemy.testing"]

a = Analysis(
    [str(REPO / "rasid_cli.py")],
    pathex=[str(REPO)],
    datas=datas,
    hiddenimports=[
        "serve", "win_install", "access", "setup_wizard", "backup", "updates",
        "pymysql", "sqlalchemy.dialects.mysql.pymysql", "openpyxl",
        "waitress", "cheroot.wsgi", "cheroot.ssl.builtin",
    ],
    excludes=EXCLUDES,
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, [],
    exclude_binaries=True,
    name="rasid",
    console=True,
    icon=ICON,
    version=os.environ.get("RASID_VERSION_FILE"),
    upx=False,
)

# rasid-open.exe: the Start-menu shortcut — opens the browser, no console window
b = Analysis([str(REPO / "rasid_open.py")], pathex=[str(REPO)], excludes=EXCLUDES)
pyz_b = PYZ(b.pure)
exe_b = EXE(
    pyz_b, b.scripts, [],
    exclude_binaries=True,
    name="rasid-open",
    console=False,
    icon=ICON,
    version=os.environ.get("RASID_VERSION_FILE"),
    upx=False,
)
coll = COLLECT(exe, a.binaries, a.datas, exe_b, b.binaries, b.datas, name="rasid", upx=False)
