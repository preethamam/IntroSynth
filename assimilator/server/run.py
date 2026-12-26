"""Start the app and open it in the browser."""
import secrets
import socket
import threading
import webbrowser

import uvicorn

from .app import create_app
from .library import Library


def serve(port=0, browser=True):
    library = Library()
    key = secrets.token_urlsafe(24)
    app = create_app(library, key)
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", port))
        address = f"http://127.0.0.1:{listener.getsockname()[1]}/?key={key}"
        print(f"The app is running at {address}\nPress Ctrl+C here to close it.", flush=True)
        if browser:
            threading.Timer(1, webbrowser.open, [address]).start()
        server = uvicorn.Server(uvicorn.Config(app, log_level="warning", timeout_graceful_shutdown=3))
        try:
            server.run([listener])
        except KeyboardInterrupt:
            pass
        finally:
            app.state.jobs.stop()
            app.state.jobs.wait(20)  # finished papers are saved; the readers end with this process
