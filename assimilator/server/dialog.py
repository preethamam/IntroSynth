"""The computer's own window for choosing a folder. A web page can't show one that returns the path."""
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


def show():
    import tkinter
    from tkinter import filedialog

    window = tkinter.Tk()
    window.withdraw()
    window.attributes("-topmost", True)  # in front of the browser
    print(filedialog.askdirectory(parent=window, title="Choose the folder with your PDFs", mustexist=True) or "")
