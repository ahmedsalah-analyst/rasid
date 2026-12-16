"""
rasid_cli.py — the entry point of rasid.exe (the installed program).

    rasid.exe                 same as "rasid.exe serve"
    rasid.exe serve           runs Rasid (what the Windows service runs)
    rasid.exe version         prints the version
    rasid.exe open            opens Rasid in the browser (rasid-open.exe does the same, no window)
    rasid.exe install | pre-upgrade | stop-services | uninstall | setup-url
                              installer steps — see win_install.py (administrator rights)
"""
import sys

INSTALL_COMMANDS = {"install", "pre-upgrade", "stop-services", "uninstall", "setup-url"}


def open_in_browser() -> int:
    import webbrowser
    import access
    try:
        url = access.public_url_file().read_text(encoding="utf-8").strip()
    except OSError:
        url = f"http://127.0.0.1:{access.DEFAULT_PORT}/"
    if not url.startswith(("http://", "https://")):
        return 1
    webbrowser.open(url)
    return 0


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    cmd = argv[0] if argv else "serve"
    if cmd == "serve":
        import serve
        serve.main()
        return 0
    if cmd in ("version", "--version"):
        from version import __version__
        print(__version__)
        return 0
    if cmd == "open":
        return open_in_browser()
    if cmd in INSTALL_COMMANDS:
        import win_install
        return win_install.cli(cmd, argv[1:])
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main())
