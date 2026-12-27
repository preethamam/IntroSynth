"""Download the two readers, Docling and PaddleOCR-VL, into the app's own folder.

They take many GB, so they are not part of the installer. Every reader has to read a test page before it counts as
ready. uv, a small program that comes with the app, gets Python and the packages; the other files are in downloads.json.
"""
import hashlib
import json
import os
import shutil
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from ..settings import (CAN_INSTALL_PADDLE, RECIPES, SOURCE, WORKER_MB, Settings, _ask_nvidia, mark_ready, model_folders, reader_folder, reader_python, recipe,
                        unmark_ready)

HERE = SOURCE / "assimilator" / "readers"
RUNTIME = "msvc-runtime; sys_platform == 'win32'"  # Microsoft's runtime files, which a new Windows computer may lack
DOCLING_PACKAGES = ("docling>=2.159,<3", "pypdfium2>=5", "psutil>=5.9", RUNTIME)
PADDLE_PACKAGES = ("paddleocr[doc-parser]==3.8.0", "pypdfium2>=5", "psutil>=5.9", RUNTIME)
TITLES = {"docling": "Docling", "paddle": "PaddleOCR-VL"}
TRIES = 3  # a virus scanner or a weak connection can disturb a download; finished parts are not repeated
FREE_GB = {"docling": 7, "paddle": 10}  # while installing; at most 14 GB were used in a test, and 12 GB stay in use
CUDA_13_DRIVER = 580  # the oldest NVIDIA driver for CUDA 13
QUESTION = '[["cracks in walls", "Cracks in old walls."]]'  # a first question, so that the language model is downloaded too


class SetupError(Exception):
    pass


def find_uv():
    bundled = SOURCE / "tools" / ("uv.exe" if sys.platform == "win32" else "uv")
    beside = shutil.which("uv", path=str(Path(sys.executable).parent) + os.pathsep + str(Path(sys.executable).parent / "Scripts"))
    return str(bundled) if bundled.is_file() else beside or shutil.which("uv")


def missing():
    """The readers that this computer still needs."""
    settings = Settings.load()
    return [name for name in RECIPES if not (settings.has_docling() if name == "docling" else settings.has_paddle(False) or not CAN_INSTALL_PADDLE)]


def programs():
    """[(kind of llama.cpp, number of the GPU for the test)], best first. The processor always works."""
    cards = [(int(memory), int(number)) for number, memory in _ask_nvidia("memory.total") if memory.strip().isdigit() and int(memory) >= WORKER_MB]
    if not cards:
        return [("cpu", None)]
    free = {int(number): int(memory) for number, memory in _ask_nvidia("memory.free") if memory.strip().isdigit()}
    card = max((number for _, number in cards), key=lambda number: free.get(number, 0))
    driver = next((version for number, version in _ask_nvidia("driver_version") if int(number) == card), "").strip().split(".")[0]
    newest = [("cuda-13.5", card)] if driver.isdigit() and int(driver) >= CUDA_13_DRIVER else []
    return [*newest, ("cuda-12.4", card), ("cpu", None)]


class ReaderSetup:
    def __init__(self):
        self._lock = threading.Lock()
        self._runtime = threading.Lock()
        self._stop = threading.Event()
        self._processes = set()
        self._thread = None
        self._active = False
        self._parts = {}
        self._error = ""
        self._started = self._seconds = 0.0
        self._free = 0

    def state(self):
        """parts: one per reader, whose state is "working", "ready" or "failed"."""
        with self._lock:
            parts = [{"name": name, "title": TITLES[name], **part} for name, part in self._parts.items()]
            active, error = self._active, self._error
        gigabytes = 0.0
        if active and self._free:  # the disk space used since the start is close enough, and quick to find
            gigabytes = round(max(0, self._free - shutil.disk_usage(reader_folder()).free) / 1e9, 1)
        seconds = round(time.monotonic() - self._started) if active else round(self._seconds)
        return {"active": active, "stopped": self._stop.is_set(), "error": error, "seconds": seconds, "gigabytes": gigabytes, "parts": parts}

    def _set(self, name, **changes):
        with self._lock:
            self._parts[name].update(changes)

    def start(self, again=False):
        """Install what is missing, or with again=True everything. Does nothing if there is nothing to do."""
        names = [name for name in RECIPES if name == "docling" or CAN_INSTALL_PADDLE] if again else missing()
        with self._lock:
            if self._active or not names:
                return
            self._active, self._error = True, ""
            self._parts = {name: {"state": "working", "message": "Waiting", "error": ""} for name in names}
            self._started, self._free = time.monotonic(), 0
            self._stop.clear()
            self._thread = threading.Thread(target=self._run, args=(names,), daemon=True)
            self._thread.start()

    def stop(self):
        self._stop.set()
        with self._lock:
            processes = list(self._processes)
        for process in processes:
            if process.poll() is None:
                _kill(process)

    def wait(self, seconds=None):
        if self._thread:
            self._thread.join(seconds)

    def _run(self, names):
        error = ""
        try:
            self._prepare(names)
            with ThreadPoolExecutor(len(names)) as pool:  # mostly downloads, so both at the same time
                results = list(pool.map(self._install, names))
            if all(results):
                shutil.rmtree(reader_folder() / "downloads", ignore_errors=True)  # only needed while installing
        except (SetupError, OSError) as problem:
            error = "" if self._stop.is_set() else str(problem)
        with self._lock:
            self._active, self._error, self._seconds = False, error, time.monotonic() - self._started

    def _prepare(self, names):
        """Everything that both readers need."""
        folder = reader_folder()
        self._uv = find_uv()
        if not self._uv:
            raise SetupError("The program uv was not found. Install it from https://docs.astral.sh/uv and try again.")
        folder.mkdir(parents=True, exist_ok=True)
        self._free, needed = shutil.disk_usage(folder).free, sum(FREE_GB[name] for name in names)
        if self._free < needed * 1e9:
            raise SetupError(f"There is not enough free disk space: {needed} GB are needed, and {self._free / 1e9:.0f} GB are free. Free some space, then press Try again.")
        self._environment = {
            **{name: value for name, value in os.environ.items() if not name.startswith(("UV_", "VIRTUAL_ENV", "CONDA_", "PYTHON"))}, **model_folders(),
            "UV_PYTHON_INSTALL_DIR": str(folder / "python"), "UV_CACHE_DIR": str(folder / "downloads" / "packages"), "UV_NO_CONFIG": "1",
            "UV_PYTHON_PREFERENCE": "only-managed", "UV_NO_PROGRESS": "1", "PYTHONPATH": str(SOURCE), "PYTHONUTF8": "1",
        }
        for name in names:
            unmark_ready(name)
        self._call(names[0], "Downloading Python", [self._uv, "python", "install", "--no-bin", "--no-registry", "3.12"])

    def _install(self, name):
        try:
            details = {"docling": self._docling, "paddle": self._paddle}[name]()
            mark_ready(name, recipe(name), **details)
        except (SetupError, OSError) as problem:
            self._set(name, state="failed", message="Stopped" if self._stop.is_set() else "", error="" if self._stop.is_set() else str(problem))
            return False
        self._set(name, state="ready", message="Ready")
        return True

    def _packages(self, name, *packages):
        """Make the Python environment of a reader."""
        python = str(reader_python(name))
        self._call(name, "Preparing", [self._uv, "venv", "--python", "3.12", "--clear", str(python_folder(name))])
        constraint = ["--constraint", str(HERE / f"{name}-versions.txt")]  # newer versions may not work together
        backend = ["--torch-backend", "auto"] if name == "docling" else []
        self._call(name, "Downloading the program", [self._uv, "pip", "install", "--python", python, *backend, *constraint, *packages])
        if sys.platform == "win32":
            self._runtime_files(name)
        return python

    def _runtime_files(self, name):
        """Put Microsoft's runtime files beside Python itself, where every library finds them."""
        with self._runtime:
            for base in (reader_folder() / "python").glob("cpython-*"):
                _copy_runtime(name, base)

    def _docling(self):
        python = self._packages("docling", *DOCLING_PACKAGES)
        self._read_test_page("docling", python)
        self._call("docling", "Downloading the language model", [python, "-m", "assimilator.references.judge", "2"], given=QUESTION)
        self._call("docling", "Downloading the originality check", [python, "-m", "assimilator.drafting.closeness", "2"], given='["Cracks matter."]\n["Cracks matter."]\n')
        return {}

    def _paddle(self):
        files = json.loads((HERE / "downloads.json").read_text(encoding="utf-8"))
        kinds, folder = programs(), reader_folder()
        engine = files["engine"]["cpu" if kinds[0][0] == "cpu" else "gpu"]
        with ThreadPoolExecutor(2) as pool:
            models = [pool.submit(self._download, file, folder / "models" / name) for name, file in files["models"].items()]
            try:
                python = self._packages("paddle", engine, *PADDLE_PACKAGES)
                self._set("paddle", message="Downloading the models")
            finally:
                for model in models:
                    model.result()
        for kind, gpu in kinds:
            self._set("paddle", message="Downloading the program that runs the models")
            self._program(files["programs"][kind])
            options = ["--threads", "4", "--server", str(folder / "llama" / "llama-server.exe")]
            options += ["--model", str(folder / "models" / "model.gguf"), "--mmproj", str(folder / "models" / "mmproj.gguf")]
            options += [] if gpu is None else ["--gpu", str(gpu)]
            visible = {"CUDA_DEVICE_ORDER": "PCI_BUS_ID", "CUDA_VISIBLE_DEVICES": "-1" if gpu is None else str(gpu)}
            try:
                self._read_test_page("paddle", python, options, visible)
                return {"gpu": gpu is not None}
            except SetupError:
                if kind == "cpu" or self._stop.is_set():
                    raise

    def _program(self, files):
        target = reader_folder() / "llama"
        shutil.rmtree(target, ignore_errors=True)
        for file in files:
            archive = reader_folder() / "downloads" / file["url"].rsplit("/", 1)[1]
            self._download(file, archive)
            with zipfile.ZipFile(archive) as content:
                content.extractall(target)
        _copy_runtime("paddle", target)

    def _read_test_page(self, name, python, options=(), extra=None):
        """Read a scanned page, which needs all the models."""
        page = json.dumps({"pdf": str(HERE / "sample.pdf"), "first": 1, "last": 1}) + "\n"
        self._call(name, "Downloading the models and reading a test page", [python, "-m", "assimilator.readers.worker", name, *options], extra, given=page, wanted="Cracks")

    def _download(self, file, target):
        """Download one file, continue it after an interruption, and check that it is complete."""
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.is_file() and _sha256(target) == file["sha256"]:
            return
        part = target.with_name(target.name + ".part")
        problem = None
        for number in range(TRIES * 2):
            if number and self._stop.wait(2 * number) or self._stop.is_set():
                raise SetupError("Stopped")
            try:
                self._fetch(file["url"], part)
                if _sha256(part) == file["sha256"]:
                    part.replace(target)
                    return
                part.unlink()
                problem = "the file arrived damaged"
            except OSError as error:  # also every network error
                problem = error
        raise SetupError(f"A download from {file['url'].split('/')[2]} did not work: {problem}")

    def _fetch(self, url, part):
        done = part.stat().st_size if part.is_file() else 0
        request = urllib.request.Request(url, headers={"User-Agent": "IntroSynth", **({"Range": f"bytes={done}-"} if done else {})})
        try:
            answer = urllib.request.urlopen(request, timeout=60)
        except urllib.error.HTTPError as error:
            if error.code == 416:  # everything is there already
                return
            raise
        with answer, open(part, "ab" if answer.status == 206 else "wb") as file:
            while block := answer.read(2**20):
                if self._stop.is_set():
                    raise SetupError("Stopped")
                file.write(block)
            if answer.length:  # bytes that were announced but did not arrive
                raise OSError("the connection was interrupted")

    def _call(self, name, step, command, extra=None, **options):
        """Run one step, again if it fails."""
        for left in reversed(range(TRIES)):
            if self._stop.is_set():
                raise SetupError("Stopped")
            try:
                return self._call_once(name, step, command, {**self._environment, **(extra or {})}, **options)
            except SetupError:
                if not left:
                    raise

    def _call_once(self, name, step, command, environment, given="", wanted=""):
        """Run one step, and keep its output in the log of this reader."""
        self._set(name, message=step)
        hidden = {"creationflags": subprocess.CREATE_NO_WINDOW} if sys.platform == "win32" else {}
        last = []
        with open(reader_folder() / f"{name}.log", "a", encoding="utf-8") as log:
            log.write(f"\n{step}\n")
            process = subprocess.Popen(
                command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=environment, text=True, encoding="utf-8", errors="replace", **hidden)
            with self._lock:
                self._processes.add(process)
            try:
                process.stdin.write(given)
                process.stdin.close()
            except OSError:
                pass  # it has ended already, which its exit code shows
            for line in process.stdout:
                log.write(line)
                log.flush()
                last = [*last[-40:], line.strip()]
            code = process.wait()
            with self._lock:
                self._processes.discard(process)
        if code or wanted not in "\n".join(last):
            reasons = [line for line in last if line.lower().startswith(("error", "cause", '{"error'))] or [line for line in last if line][-1:]
            raise SetupError(f"{step} did not work: {(' '.join(reasons) or 'no message')[:300]}")


def python_folder(name):
    return reader_folder() / f"{name}-env"


def _copy_runtime(name, target):
    for file in {path.name.lower(): path for path in python_folder(name).glob("**/*140*.dll") if "site-packages" not in path.parts}.values():
        if not (target / file.name).exists():
            shutil.copyfile(file, target / file.name)


def _sha256(path):
    with open(path, "rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def _kill(process):
    if sys.platform == "win32":
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(process.pid)], capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW)
    else:
        process.kill()
