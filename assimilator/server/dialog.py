"""Folders on the user's computer: open one in the file manager, or list them for the app's own folder chooser.

The chooser of Windows can't have the app's colours, because it always follows the computer.
"""
import os
import stat
import subprocess
import sys
from pathlib import Path

PLACES = ("Desktop", "Documents", "Downloads")


def open_folder(folder):
    """Show the folder in the file manager, or open a file with its program."""
    if sys.platform == "win32":
        os.startfile(folder)
    else:
        subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", str(folder)])


def places():
    """Where most users look first: [{name, path}]."""
    home = Path.home()
    cloud = [Path(os.environ[name]) for name in ("OneDriveConsumer", "OneDriveCommercial", "OneDrive") if os.environ.get(name)]
    found = [(path.name, path) for path in dict.fromkeys(cloud)] + [(name, home / name) for name in PLACES] + [("Home folder", home)]
    drives = [(drive, Path(drive)) for drive in os.listdrives()] if sys.platform == "win32" else [("Computer", Path("/"))]
    return [{"name": name, "path": str(path)} for name, path in [*found, *drives] if _is_folder(path)]


def look_into(folder):
    """The folders in this one, without hidden ones, and how many PDF files it has. Raises OSError if it can't be opened."""
    folders, pdfs = [], 0
    with os.scandir(folder) as entries:
        for entry in entries:
            try:
                if entry.is_dir():
                    if not entry.name.startswith((".", "$")) and not _is_hidden(entry):
                        folders.append(entry.name)
                elif entry.name.lower().endswith(".pdf"):
                    pdfs += 1
            except OSError:
                continue
    parent = folder.parent
    return {"path": str(folder), "parent": "" if parent == folder else str(parent), "pdfs": pdfs,
            "folders": [{"name": name, "path": str(folder / name)} for name in sorted(folders, key=str.lower)]}


def _is_folder(path):
    try:
        return path.is_dir()
    except OSError:  # for example an empty card reader
        return False


def _is_hidden(entry):
    return bool(getattr(entry.stat(follow_symlinks=False), "st_file_attributes", 0) & getattr(stat, "FILE_ATTRIBUTE_HIDDEN", 2))
