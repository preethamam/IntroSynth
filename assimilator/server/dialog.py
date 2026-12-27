"""Folders on the user's computer: open one, or choose one when the app runs in the browser (the app's own window has a dialog itself)."""
import os
import subprocess
import sys


def choose_folder():
    """The chosen folder, "" if the user cancelled, or None if there is no such window here."""
    hidden = {"creationflags": subprocess.CREATE_NO_WINDOW} if sys.platform == "win32" else {}
    command = [sys.executable] if getattr(sys, "frozen", False) else [sys.executable, "-m", "assimilator"]
    try:  # in its own process, because macOS allows windows only in the main thread
        run = subprocess.run([*command, "choose-folder"], capture_output=True, text=True, encoding="utf-8", timeout=600, **hidden)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return run.stdout.strip() if run.returncode == 0 else None


def open_folder(folder):
    """Show the folder in the file manager."""
    if sys.platform == "win32":
        os.startfile(folder)
    else:
        subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", str(folder)])


def show():
    import tkinter
    from tkinter import filedialog

    window = tkinter.Tk()
    window.withdraw()
    window.attributes("-topmost", True)  # in front of the browser
    print(filedialog.askdirectory(parent=window, title="Choose the folder with your PDFs", mustexist=True) or "")
