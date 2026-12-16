"""rasid-open.exe — opens Rasid in the browser without a console window (Start-menu shortcut)."""
import sys

from rasid_cli import open_in_browser

if __name__ == "__main__":
    sys.exit(open_in_browser())
