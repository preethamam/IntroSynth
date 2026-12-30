"""Start the app: a local server for the pages, and the window that shows them."""
import ctypes
import json
import secrets
import socket
import sys
import threading
import urllib.request
import webbrowser

import uvicorn

from ..settings import OLD_APP, move_old_folder, old_folder, settings_file
from .app import COOKIE, create_app
from .library import Library
from .window import AppWindow, NoWindow


def running_file():
    """While the app runs, this file holds its address, so that a second start opens the same app."""
    return settings_file().parent / "running.json"


def running(file=None, cookie=COOKIE):
    """The address of the app if it is already running, or None."""
    try:
        saved = json.loads((file or running_file()).read_text(encoding="utf-8"))
        port, key = int(saved["port"]), str(saved["key"])
        question = urllib.request.Request(f"http://127.0.0.1:{port}/api/job", headers={"Cookie": f"{cookie}={key}"})
        with urllib.request.urlopen(question, timeout=5) as answer:
            json.load(answer)
    except (OSError, ValueError, KeyError, TypeError):
        return None
    return f"http://127.0.0.1:{port}/?key={key}"


def bring_to_front(address):
    """Show the window of the app that is already running, or open its page if it has none."""
    base, key = address.split("/?key=")
    if sys.platform == "win32":
        ctypes.windll.user32.AllowSetForegroundWindow(-1)  # otherwise Windows lets only this second start come to the front
    question = urllib.request.Request(f"{base}/api/show", method="POST", headers={"Cookie": f"{COOKIE}={key}"})
    try:
        with urllib.request.urlopen(question, timeout=5) as answer:
            shown = json.load(answer)["shown"]
    except (OSError, ValueError, KeyError):
        shown = False
    if not shown:
        webbrowser.open(address)


def serve(port=0, show="window"):
    """Run the app until it is closed. show: "window", "browser", or "nothing" to only print the address."""
    old = old_folder()
    if address := running() or old and running(old / "running.json", OLD_APP):
        print(f"The app is already running at {address}\nTo start a new version, quit that one first.", flush=True)
        if show != "nothing":
            bring_to_front(address)
        return
    move_old_folder()
    library = Library()
    key = secrets.token_urlsafe(24)
    app = create_app(library, key)
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", port))
        address = f"http://127.0.0.1:{listener.getsockname()[1]}/?key={key}"
        running_file().write_text(json.dumps({"port": listener.getsockname()[1], "key": key}), encoding="utf-8")
        server = uvicorn.Server(uvicorn.Config(app, log_level="warning", timeout_graceful_shutdown=3))
        app.state.quit = lambda: setattr(server, "should_exit", True)
        app.state.setup.start()  # installs the readers if they are missing or outdated
        app.state.updates.start()
        try:
            if show != "window" or not run_in_window(app, server, listener, address):
                print(f"The app is running at {address}\nPress Ctrl+C here to close it.", flush=True)
                if show != "nothing":
                    threading.Timer(1, webbrowser.open, [address]).start()
                server.run([listener])
        except KeyboardInterrupt:
            pass
        finally:
            running_file().unlink(missing_ok=True)
            app.state.setup.stop()
            app.state.jobs.stop()
            app.state.drafts.stop()
            app.state.downloads.stop()
            app.state.drafts.wait(10)
            app.state.jobs.wait(20)  # finished papers are saved; the readers end with this process
            app.state.updates.finish()  # a new version is installed when this process has ended


def run_in_window(app, server, listener, address):
    """Show the app in its own window until the user closes it. False if this computer can't show one."""
    def busy():
        if app.state.jobs.state().get("active"):
            return "Papers are being processed. Finished papers are kept, and you can continue later. Close anyway?"
        if app.state.drafts.active():
            return "Drafts are being written. If you close the app now, they stay unfinished, but what an online model has written so far must be paid. Close anyway?"
        if app.state.downloads.active():
            return "A model for drafts is still being downloaded. You can continue the download later. Close anyway?"
        if app.state.setup.state()["active"]:
            return "The reading tools are still being installed. The installation continues the next time you start the app. Close anyway?"
        return None

    try:
        window = AppWindow(address, busy)
    except NoWindow as problem:
        print(f"The app can't open its own window here, so it opens in the browser. {problem}", flush=True)
        return False
    app.state.window, app.state.quit = window, window.close
    thread = threading.Thread(target=server.run, args=([listener],), daemon=True)
    thread.start()
    try:
        window.run()
    except NoWindow as problem:
        print(f"The app can't open its own window here, so it opens in the browser. {problem}", flush=True)
        app.state.window, app.state.quit = None, lambda: setattr(server, "should_exit", True)
        webbrowser.open(address)
        thread.join()
        return True
    server.should_exit = True
    thread.join(10)
    return True
