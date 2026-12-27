"""Download the reading tool (Docling and PyTorch) into a folder of its own.

It takes several GB, so it is not part of the installer. uv, a small program that comes with the app, gets Python
and the right PyTorch for the graphics card of this computer.
"""
import json
import os
import shutil
import subprocess
import sys
import threading
import time

from ..settings import SOURCE, reader_folder, reader_python, reader_ready

HERE = SOURCE / "assimilator" / "readers"
PACKAGES = ("docling>=2.159,<3", "pypdfium2>=5", "psutil>=5.9")
TRIES = 3  # a virus scanner or a weak connection can disturb a download; finished parts are not repeated
FREE_GB = 12  # while installing; less stays in use
MODELS = '[["cracks in walls", "Cracks in old walls."]]'  # a first question, so that the language model is downloaded too


class SetupError(Exception):
    pass


def find_uv():
    bundled = SOURCE / "tools" / ("uv.exe" if sys.platform == "win32" else "uv")
    return str(bundled) if bundled.is_file() else shutil.which("uv")


class ReaderSetup:
    def __init__(self):
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._process = None
        self._thread = None
        self._state = {"active": False, "message": "", "error": "", "seconds": 0}
        self._started = 0.0
        self._free = 0

    def state(self):
        with self._lock:
            state = dict(self._state)
        if state["active"]:
            state["seconds"] = round(time.monotonic() - self._started)
            if self._free:  # the disk space used since the start is close enough, and quick to find
                state["message"] += f", {max(0, self._free - shutil.disk_usage(reader_folder()).free) / 1e9:.1f} GB so far"
        return state

    def _set(self, **changes):
        with self._lock:
            self._state.update(changes)

    def start(self):
        with self._lock:
            if self._state["active"]:
                return
            self._state = {"active": True, "message": "Starting", "error": "", "seconds": 0}
            self._started = time.monotonic()
            self._stop.clear()
            self._free = 0
            self._thread = threading.Thread(target=self._run, daemon=True)
            self._thread.start()

    def stop(self):
        self._stop.set()
        process = self._process
        if process and process.poll() is None:
            _kill(process)

    def wait(self, seconds=None):
        if self._thread:
            self._thread.join(seconds)

    def _run(self):
        error = ""
        try:
            self._install()
        except (SetupError, OSError) as problem:
            error = "" if self._stop.is_set() else str(problem)
        seconds = round(time.monotonic() - self._started)
        self._set(active=False, seconds=seconds, error=error, message="Stopped" if self._stop.is_set() else "" if error else "Ready")

    def _install(self):
        uv, folder = find_uv(), reader_folder()
        if not uv:
            raise SetupError("The program uv was not found. Install it from https://docs.astral.sh/uv and try again.")
        folder.mkdir(parents=True, exist_ok=True)
        free = shutil.disk_usage(folder).free
        if free < FREE_GB * 1e9:
            raise SetupError(f"There is not enough free disk space: {FREE_GB} GB are needed, and {free / 1e9:.0f} GB are free.")
        self._free = free
        reader_ready().unlink(missing_ok=True)
        environment = {
            **{name: value for name, value in os.environ.items() if not name.startswith(("UV_", "VIRTUAL_ENV", "CONDA_", "PYTHON"))},
            "UV_PYTHON_INSTALL_DIR": str(folder / "python"), "UV_CACHE_DIR": str(folder / "downloads"), "UV_NO_CONFIG": "1", "UV_LINK_MODE": "copy",
            "UV_PYTHON_PREFERENCE": "only-managed", "UV_NO_PROGRESS": "1", "PYTHONPATH": str(SOURCE), "PYTHONUTF8": "1", "HF_HUB_DISABLE_TELEMETRY": "1",
        }
        python = str(reader_python())
        self._call("Downloading Python", [uv, "venv", "--python", "3.12", "--clear", str(folder / "env")], environment)
        versions = ["--constraint", str(HERE / "versions.txt")]  # newer versions may not work together
        self._call("Downloading Docling and PyTorch", [uv, "pip", "install", "--python", python, "--torch-backend", "auto", *versions, *PACKAGES], environment)
        page = json.dumps({"pdf": str(HERE / "sample.pdf"), "first": 1, "last": 1}) + "\n"  # a scanned page, which needs all the models
        self._call("Downloading and testing the reading models", [python, "-m", "assimilator.readers.worker", "docling"], environment, given=page, wanted='"markdown"')
        self._call("Downloading the language model", [python, "-m", "assimilator.references.judge", "2"], environment, given=MODELS)
        reader_ready().write_text("The reading tool is complete.\n", encoding="utf-8")
        shutil.rmtree(folder / "downloads", ignore_errors=True)  # only needed while installing

    def _call(self, step, command, environment, **options):
        """Run one step, again if it fails."""
        for left in reversed(range(TRIES)):
            if self._stop.is_set():
                raise SetupError("Stopped")
            try:
                return self._call_once(step, command, environment, **options)
            except SetupError:
                if not left:
                    raise

    def _call_once(self, step, command, environment, given="", wanted=""):
        """Run one step, and keep its output in the log."""
        self._set(message=step)
        hidden = {"creationflags": subprocess.CREATE_NO_WINDOW} if sys.platform == "win32" else {}
        last = []
        with open(reader_folder() / "setup.log", "a", encoding="utf-8") as log:
            log.write(f"\n{step}\n")
            self._process = subprocess.Popen(
                command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=environment, text=True, encoding="utf-8", errors="replace", **hidden)
            try:
                self._process.stdin.write(given)
                self._process.stdin.close()
            except OSError:
                pass  # it has ended already, which its exit code shows
            for line in self._process.stdout:
                log.write(line)
                log.flush()
                last = [*last[-20:], line.strip()]
        if self._process.wait() or wanted not in "\n".join(last):
            reasons = [line for line in last if line.lower().startswith(("error", "cause"))] or [line for line in last if line][-1:]
            reason = " ".join(reasons) or "no message"
            raise SetupError(f"{step} did not work: {reason[:300]}")


def _kill(process):
    if sys.platform == "win32":
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(process.pid)], capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW)
    else:
        process.kill()
