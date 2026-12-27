"""Start the app and open it in the browser."""
import json
import secrets
import socket
import threading
import urllib.request
import webbrowser

import uvicorn

from ..settings import OLD_APP, move_old_folder, old_folder, settings_file
from .app import COOKIE, create_app
from .library import Library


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


def serve(port=0, browser=True):
    old = old_folder()
    if address := running() or old and running(old / "running.json", OLD_APP):
        print(f"The app is already running at {address}\nTo start a new version, quit that one first.", flush=True)
        if browser:
            webbrowser.open(address)
        return
    move_old_folder()
    library = Library()
    key = secrets.token_urlsafe(24)
    app = create_app(library, key)
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", port))
        address = f"http://127.0.0.1:{listener.getsockname()[1]}/?key={key}"
        running_file().write_text(json.dumps({"port": listener.getsockname()[1], "key": key}), encoding="utf-8")
        print(f"The app is running at {address}\nPress Ctrl+C here to close it.", flush=True)
        if browser:
            threading.Timer(1, webbrowser.open, [address]).start()
        server = uvicorn.Server(uvicorn.Config(app, log_level="warning", timeout_graceful_shutdown=3))
        app.state.quit = lambda: setattr(server, "should_exit", True)
        app.state.setup.start()  # installs the readers if they are missing or outdated
        try:
            server.run([listener])
        except KeyboardInterrupt:
            pass
        finally:
            running_file().unlink(missing_ok=True)
            app.state.setup.stop()
            app.state.jobs.stop()
            app.state.jobs.wait(20)  # finished papers are saved; the readers end with this process
