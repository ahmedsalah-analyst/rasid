"""
installer/build.py — builds dist/Rasid-Setup-<version>.exe

    .venv\\Scripts\\python installer\\build.py            build the installer
    .venv\\Scripts\\python installer\\build.py --no-setup  stop after build\\stage (no Inno Setup)

Needs (see docs): the packages in requirements-build.txt, Inno Setup 6, and in .tools\\
  mariadb-11.4.5-winx64\\   the official MariaDB ZIP for Windows, extracted
  WinSW.NET461.exe          WinSW 2.12.0 (runs rasid.exe as a Windows service)
Both are checked against the SHA-256 values below before they go into the installer.
"""
from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
TOOLS = REPO / ".tools"
BUILD = REPO / "build"
STAGE = BUILD / "stage"
DIST = REPO / "dist"

WINSW = TOOLS / "WinSW.NET461.exe"
WINSW_SHA256 = "b5066b7bbdfba1293e5d15cda3caaea88fbeab35bd5b38c41c913d492aadfc4f"
MARIADB = TOOLS / "mariadb-11.4.5-winx64"
# the smallest set that initialises, runs and administers the embedded database (~38 MB of 280)
MARIADB_BIN = ["mariadbd.exe", "mysqld.exe", "server.dll", "mariadb-install-db.exe", "mariadb-admin.exe",
               "mariadb.exe", "mariadb-dump.exe", "mariadb-upgrade.exe"]
MARIADB_SHARE_DIRS = ["english", "charsets"]
ISCC_CANDIDATES = [Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Inno Setup 6" / "ISCC.exe",
                   Path(r"C:\Program Files (x86)\Inno Setup 6\ISCC.exe"),
                   Path(r"C:\Program Files\Inno Setup 6\ISCC.exe")]

sys.path.insert(0, str(REPO))
from version import __version__ as VERSION  # noqa: E402


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def step(msg: str) -> None:
    print(f"\n== {msg}", flush=True)


def check_tools() -> Path | None:
    if not WINSW.exists() or sha256(WINSW) != WINSW_SHA256:
        sys.exit(f"{WINSW} is missing or not the expected WinSW 2.12.0 build")
    for name in MARIADB_BIN:
        if not (MARIADB / "bin" / name).exists():
            sys.exit(f"{MARIADB / 'bin' / name} is missing — extract the MariaDB 11.4.5 ZIP into .tools")
    return next((p for p in ISCC_CANDIDATES if p.exists()), None)


def make_icon() -> Path:
    from PIL import Image
    ico = BUILD / "rasid.ico"
    img = Image.open(REPO / "frontend" / "img" / "icon-512.png").convert("RGBA")
    img.save(ico, sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    return ico


def version_file() -> Path:
    parts = (VERSION.split("+")[0].split("-")[0].split(".") + ["0", "0", "0"])[:4]
    nums = ", ".join(str(int(p)) for p in parts)
    f = BUILD / "version_info.txt"
    f.write_text(f"""VSVersionInfo(
  ffi=FixedFileInfo(filevers=({nums}), prodvers=({nums})),
  kids=[StringFileInfo([StringTable('040904B0', [
    StringStruct('CompanyName', 'Rasid'),
    StringStruct('FileDescription', 'Rasid'),
    StringStruct('FileVersion', '{VERSION}'),
    StringStruct('ProductName', 'Rasid'),
    StringStruct('ProductVersion', '{VERSION}'),
    StringStruct('LegalCopyright', 'GPL-3.0-or-later')])]),
    VarFileInfo([VarStruct('Translation', [1033, 1200])])]
)
""", encoding="utf-8")
    return f


def pyinstaller(ico: Path, vfile: Path) -> Path:
    env = dict(os.environ, RASID_ICON=str(ico), RASID_VERSION_FILE=str(vfile))
    subprocess.run([sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean",
                    "--distpath", str(BUILD / "pyi"), "--workpath", str(BUILD / "pyi-work"),
                    str(REPO / "installer" / "rasid.spec")], check=True, env=env, cwd=REPO)
    return BUILD / "pyi" / "rasid"


THIRD_PARTY = """Rasid ships with these programs. Each keeps its own licence.

MariaDB Server 11.4.5 (folder mariadb\\) — GNU General Public License version 2.
  https://mariadb.org — the full licence text is in mariadb\\COPYING.

WinSW 2.12.0 (service\\RasidService.exe) — MIT License.
  https://github.com/winsw/winsw
  Copyright (c) 2008-2020 Kohsuke Kawaguchi, Sun Microsystems, Inc., CloudBees, Inc.,
  Oleg Nenashev and other contributors.
  Permission is hereby granted, free of charge, to any person obtaining a copy of this
  software and associated documentation files (the "Software"), to deal in the Software
  without restriction, including without limitation the rights to use, copy, modify,
  merge, publish, distribute, sublicense, and/or sell copies of the Software, and to
  permit persons to whom the Software is furnished to do so, subject to the following
  conditions: The above copyright notice and this permission notice shall be included in
  all copies or substantial portions of the Software.
  THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED,
  INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY, FITNESS FOR A
  PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT
  HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF
  CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE
  OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.

IBM Plex Sans Arabic — SIL Open Font License 1.1 (see the fonts folder).
The Python packages inside _internal keep their own licences (BSD, MIT, Apache-2.0).
"""


def stage(app: Path) -> None:
    if STAGE.exists():
        shutil.rmtree(STAGE)
    shutil.copytree(app, STAGE)
    shutil.copy2(REPO / "LICENSE", STAGE / "LICENSE.txt")
    (STAGE / "THIRD-PARTY.txt").write_text(THIRD_PARTY, encoding="utf-8")
    (STAGE / "service").mkdir()
    shutil.copy2(WINSW, STAGE / "service" / "RasidService.exe")
    mdb = STAGE / "mariadb"
    (mdb / "bin").mkdir(parents=True)
    for name in MARIADB_BIN:
        shutil.copy2(MARIADB / "bin" / name, mdb / "bin" / name)
    for d in MARIADB_SHARE_DIRS:
        shutil.copytree(MARIADB / "share" / d, mdb / "share" / d)
    for f in (MARIADB / "share").glob("*.sql"):
        shutil.copy2(f, mdb / "share" / f.name)
    for f in ("COPYING", "CREDITS", "THIRDPARTY", "README.md"):
        if (MARIADB / f).exists():
            shutil.copy2(MARIADB / f, mdb / f)


def smoke() -> None:
    out = subprocess.run([str(STAGE / "rasid.exe"), "version"], capture_output=True, text=True, timeout=120)
    if out.returncode != 0 or out.stdout.strip() != VERSION:
        sys.exit(f"rasid.exe version failed: {out.returncode} {out.stdout!r} {out.stderr[-2000:]!r}")
    print("rasid.exe version ->", out.stdout.strip())


def inno(iscc: Path, ico: Path) -> Path:
    DIST.mkdir(exist_ok=True)
    subprocess.run([str(iscc), f"/DAppVersion={VERSION}", f"/DStageDir={STAGE}", f"/DOutputDir={DIST}",
                    f"/DIconFile={ico}", str(REPO / "installer" / "rasid.iss")], check=True)
    return DIST / f"Rasid-Setup-{VERSION}.exe"


def main() -> None:
    iscc = check_tools()
    BUILD.mkdir(exist_ok=True)
    step("icon + version info");  ico, vfile = make_icon(), version_file()
    step("PyInstaller");          app = pyinstaller(ico, vfile)
    step("staging");              stage(app)
    step("smoke test");           smoke()
    if "--no-setup" in sys.argv:
        print(f"\nstaged in {STAGE}")
        return
    if iscc is None:
        sys.exit("Inno Setup 6 (ISCC.exe) was not found")
    step("Inno Setup");           setup = inno(iscc, ico)
    size = setup.stat().st_size / 1024 / 1024
    print(f"\n{setup}  {size:.1f} MB  sha256={sha256(setup)}")


if __name__ == "__main__":
    main()
