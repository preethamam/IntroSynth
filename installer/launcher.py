"""Starts the installed app. PyInstaller turns this file into the program."""
import multiprocessing
import sys


def prepare():
    """The installed app has no console, so messages go to a file."""
    from assimilator.settings import settings_file

    if sys.stdout is None or sys.stderr is None:
        folder = settings_file().parent
        folder.mkdir(parents=True, exist_ok=True)
        log = open(folder / "app.log", "a", encoding="utf-8", buffering=1)
        sys.stdout = sys.stdout or log
        sys.stderr = sys.stderr or log
    if sys.platform == "win32":
        import ctypes

        ctypes.windll.kernel32.SetDllDirectoryW(None)  # otherwise the reading tool would load this program's libraries


def check():
    """Used by the build: load every part that needs a library file, because a wrong or missing one shows only when it is used."""
    import traceback

    try:
        import bz2, ctypes, hashlib, lzma, sqlite3, ssl, tkinter, zlib  # noqa: E401, F401
        from pathlib import Path
        from xml.etree import ElementTree

        import psutil
        import pypdfium2
        from rapidfuzz import fuzz

        import assimilator.server.app
        from assimilator.settings import SOURCE

        if sys.platform == "win32":  # the parts of the app's own window
            import keyring
            import webview.platforms.edgechromium  # noqa: F401

            assert "Windows" in type(keyring.get_keyring()).__module__ or "chainer" in type(keyring.get_keyring()).__module__
            keyring.get_password("IntroSynth", "check")

        ElementTree.fromstring("<a/>")
        sqlite3.connect(":memory:").execute("select 1")
        ssl.create_default_context()
        lzma.compress(b"a"), bz2.compress(b"a"), zlib.compress(b"a"), hashlib.sha256(b"a")
        tkinter.Tcl()
        psutil.virtual_memory()
        fuzz.ratio("a", "b")
        assert len(pypdfium2.PdfDocument(Path(SOURCE) / "assimilator" / "readers" / "sample.pdf")) == 1
    except Exception:
        traceback.print_exc()
        return 1
    return 0


if __name__ == "__main__":
    multiprocessing.freeze_support()
    prepare()
    if sys.argv[1:] == ["--check"]:
        sys.exit(check())
    if len(sys.argv) == 1:
        if sys.platform == "win32":
            import ctypes

            mutex = ctypes.windll.kernel32.CreateMutexW(None, False, "IntroSynthApp")  # tells the installer that the app is open
        sys.argv.append("app")
    from assimilator.__main__ import main

    main()
