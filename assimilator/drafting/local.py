"""Models that write drafts on this computer, with llama.cpp. Nothing is sent over the internet, and nothing has to be paid.

A model is offered only after a test on real papers has shown original sentences and right citations.
"""
import json
import os
import queue
import secrets
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

from ..download import DownloadError, download, part_of
from ..settings import Settings, _ask_nvidia, reader_folder
from .estimate import TOKENS_PER_WORD
from .writer import SPARE, DraftError, _read

PREFIX = "local/"  # of the IDs, so that they never look like an online model
THINKING = 6_000  # tokens, as in the test
ANSWER = 500  # tokens more than expected, for a short answer
CHECK_TOKENS = 16_000  # that the model needs to check citations
CHECK_BATCH = 2  # citations in one question: with more, a small model overlooked wrong ones
CARD_MB = 800  # that stay free on each graphics card
SMALLEST_CARD_MB = 4_000
USUAL = 75_000  # tokens for about 15 papers
START_SECONDS = 300
SPARE_DISK = 2 * 10**9


@dataclass(frozen=True)
class LocalModel:
    id: str  # also the name of the file
    name: str
    licence: str
    url: str
    sha256: str
    size: int  # bytes
    context: int  # tokens that it can read and write at most
    base_mb: int  # graphics memory without any text, measured
    token_mb: float  # and for each token
    test: str  # what the test has shown
    parts: bool = False  # a small model writes better part by part

    def needs(self, tokens):
        return round(self.base_mb + tokens * self.token_mb)


MODELS = (
    LocalModel(
        "qwen3.8-27b", "Qwen3.8 27B", "Apache 2.0",
        "https://huggingface.co/unsloth/Qwen3.8-27B-GGUF/resolve/4af51b3542f775b0a8e4b310bfb3f17e01c306c9/Qwen3.8-27B-UD-Q4_K_M.gguf",
        "1bce504dfecd84153666928a41d8a66706f0158d3a317bc5196b72819d7dc529", 16_564_259_744, 262_144, 15_600, 0.0705,
        "In small tests, 37 of 45 checked citations were right, 4 partly and 4 wrong. No copied sentence was left. On two graphics cards, a draft took about 5 minutes with 15 papers and 10 minutes with 66. The drafts were shorter than asked for."),
    LocalModel(
        "gemma4-e4b", "Gemma 4 E4B", "Apache 2.0",
        "https://huggingface.co/google/gemma-4-E4B-it-qat-q4_0-gguf/resolve/4b4a2c1d584be7264f87aac328a1bc739ce81b6c/gemma-4-E4B_q4_0-it.gguf",
        "676c35070db6dbe52f93e9c864ee0fba4eddea94b9c875d9cb10daff453fbaee", 5_154_941_280, 131_072, 3_200, 0.018,
        "In small tests, 37 of 46 checked citations were right, 7 partly and 2 wrong; the app had pointed out both wrong ones. No copied sentence was left, but 4 sentences in 7 drafts stayed close to a source. On one graphics card, a draft took about 5 minutes with 15 to 23 papers. The drafts were often shorter than asked for.", parts=True),
)


def find(name):
    return next((model for model in MODELS if model.id == name.removeprefix(PREFIX)), None)


def folder(settings):
    return Path(settings.local_folder) if settings.local_folder else reader_folder() / "models" / "drafts"


def file_of(model, settings):
    return folder(settings) / f"{model.id}.gguf"


def downloaded(model, settings):
    file = file_of(model, settings)
    return file.is_file() and file.stat().st_size == model.size


def cards(settings, field):
    """[(number, MB)] of the graphics cards that the user allows. field: "memory.total" or "memory.free"."""
    allowed = {int(number) for number in settings.gpus.split(",") if number.strip().isdigit()}
    found = [] if settings.gpus == "none" else [(int(number), int(memory)) for number, memory in _ask_nvidia(field) if memory.strip().isdigit()]
    return [(number, memory) for number, memory in found if memory >= SMALLEST_CARD_MB and (not allowed or number in allowed)]


def room(found, model):
    """How many tokens the model can have if it uses all these cards."""
    memory = sum(memory - CARD_MB for _, memory in found) - model.base_mb
    return max(0, min(model.context, int(memory / model.token_mb)))


def share(found, need, count):
    """Divide the cards into groups that can each hold the model, at most count, with as few cards as possible in each."""
    left, groups = sorted(found, key=lambda card: -card[1]), []
    while left and len(groups) < count:
        chosen, missing = [], need
        while left and missing > 0:
            number, memory = left.pop(0)
            chosen.append(number)
            missing -= memory - CARD_MB
        if missing > 0:
            break
        groups.append(sorted(chosen))
    return groups


def offer(settings):
    """The local models in the same form as the online ones. They cost nothing, and the memory of this computer limits their context."""
    found = cards(settings, "memory.total")
    return [{"id": PREFIX + model.id, "name": model.name, "quality": 0, "frontier": False, "thinks": True, "local": True, "parts": model.parts,
             "context": room(found, model), "prices": [{"from": 0, "read": 0.0, "write": 0.0}]} for model in MODELS]


def checker(settings):
    """The ID of a model on this computer that can check the citations of online drafts for nothing, or ""."""
    found = cards(settings, "memory.total") if settings.has_paddle(True) else []
    return next((PREFIX + model.id for model in sorted(MODELS, key=lambda model: model.size) if downloaded(model, settings) and room(found, model) >= CHECK_TOKENS), "")


def is_small(identifier):
    """Whether this is a model that needs small tasks, and a second look at its own judgements."""
    return any(PREFIX + model.id == identifier and model.parts for model in MODELS)


def body(messages, words, form=None, thinking=None):
    """The request for a local model, which takes only plain text. form: the JSON that the answer must be. thinking: whether it may think before it; usually only without a form."""
    thinks = form is None if thinking is None else thinking
    plain = [{**message, "content": message["content"] if isinstance(message["content"], str) else "\n\n".join(part["text"] for part in message["content"])} for message in messages]
    return {"messages": plain, "stream": True, "max_tokens": (THINKING if thinks else ANSWER) + int(words * TOKENS_PER_WORD * SPARE),
            **({"response_format": {"type": "json_schema", "json_schema": {"name": "answer", "schema": form}}} if form else {}),
            **({} if thinks else {"chat_template_kwargs": {"enable_thinking": False}}), **({"temperature": 0} if form and not thinks else {})}


class Downloads:
    """Downloads one model at a time in the background."""

    def __init__(self):
        self._lock, self._stop = threading.Lock(), threading.Event()
        self._thread, self._active, self._error = None, None, ""

    def state(self):
        settings = Settings.load()
        found, program = cards(settings, "memory.total"), settings.has_paddle(True)
        with self._lock:
            active, error = self._active, self._error
        rows = []
        for model in MODELS:
            part = part_of(file_of(model, settings))
            arrived = part.stat().st_size if part.is_file() else 0
            rows.append({"id": model.id, "name": model.name, "licence": model.licence, "test": model.test, "size": model.size, "arrived": arrived, "downloading": active == model.id,
                         "downloaded": downloaded(model, settings), "memory": round((model.needs(USUAL) + CARD_MB) / 1024), "strong": room(found, model) >= USUAL // 2})
        return {"models": rows, "folder": str(folder(settings)), "own_folder": bool(settings.local_folder), "program": program, "memory": round(sum(memory for _, memory in found) / 1024), "error": error}

    def active(self):
        with self._lock:
            return self._active is not None

    def start(self, model):
        settings = Settings.load()
        target = file_of(model, settings)
        with self._lock:
            if self._active or downloaded(model, settings):
                return
            self._error = ""
            try:
                target.parent.mkdir(parents=True, exist_ok=True)
                free, part = shutil.disk_usage(target.parent).free, part_of(target)
            except OSError:
                self._error = "This folder can't be used. Choose another one."
                return
            missing = model.size - (part.stat().st_size if part.is_file() else 0) + SPARE_DISK
            if free < missing:
                self._error = f"There is not enough free space in this folder: {missing / 1e9:.0f} GB are needed, and {free / 1e9:.0f} GB are free. Free some space, or choose a folder on another drive."
                return
            self._active = model.id
            self._stop.clear()
            self._thread = threading.Thread(target=self._run, args=(model, target), daemon=True)
            self._thread.start()

    def _run(self, model, target):
        error = ""
        try:
            download({"url": model.url, "sha256": model.sha256}, target, self._stop)
        except (DownloadError, OSError) as problem:
            error = "" if self._stop.is_set() else f"{problem}. Check your internet connection, then try again. It continues where it stopped."
        with self._lock:
            self._active, self._error = None, error

    def stop(self):
        self._stop.set()

    def wait(self, seconds=None):
        if self._thread:
            self._thread.join(seconds)

    def delete(self, model):
        target = file_of(model, Settings.load())
        for file in (target, part_of(target)):
            file.unlink(missing_ok=True)


class LocalWriter:
    """Runs the model once on each group of graphics cards that can hold it, so that several drafts are written at the same time."""

    def __init__(self, model_id, tokens, drafts, stop, slots=1):
        """slots: questions that each copy answers at the same time. They share the tokens."""
        self._slots = slots
        self._model, self._tokens, self._drafts, self._stop = find(model_id), tokens, drafts, stop
        self._processes, self._free, self._ended = [], queue.Queue(), threading.Event()
        self._key = secrets.token_urlsafe(24)  # so that no web page in the user's browser can use the model
        self._lock = threading.Lock()

    def __enter__(self):
        settings = Settings.load()
        groups = share(cards(settings, "memory.free"), self._model.needs(self._tokens), self._drafts)
        if not groups:
            raise DraftError("There is not enough free graphics memory for this model now. Close other programs that use the graphics card, or wait until your papers are read. Then try again.")
        threading.Thread(target=self._watch, daemon=True).start()
        try:
            with ThreadPoolExecutor(len(groups)) as threads:
                started = list(threads.map(lambda group: self._start(settings, group), groups))
        except BaseException:
            self.close()
            raise
        if self._stop.is_set() or not any(started):
            self.close()
            raise DraftError("Stopped before it was begun." if self._stop.is_set() else "The model could not be started. Close other programs that use the graphics card, then try again.")
        return self

    def __exit__(self, *_):
        self.close()

    def close(self):
        self._ended.set()
        with self._lock:
            processes, self._processes = self._processes, []
        for process in processes:
            process.kill()
            process.wait(20)

    def _watch(self):
        """Ends the model at once when the user stops the run, also while it reads and sends nothing."""
        while not self._ended.wait(0.3):
            if self._stop.is_set():
                self.close()

    def _start(self, settings, group):
        """Start the model on these cards. Gives False if it does not start."""
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            port = probe.getsockname()[1]
        command = [settings.server(True), "-m", str(file_of(self._model, settings)), "-c", str(self._tokens), "-np", str(self._slots), "--jinja",
                   "--reasoning-budget", str(THINKING), "--host", "127.0.0.1", "--port", str(port)]
        environment = {**os.environ, "CUDA_DEVICE_ORDER": "PCI_BUS_ID", "CUDA_VISIBLE_DEVICES": ",".join(map(str, group)), "LLAMA_API_KEY": self._key}
        hidden = {"creationflags": subprocess.CREATE_NO_WINDOW} if sys.platform == "win32" else {}
        with self._lock:
            if self._ended.is_set():
                return False
            try:
                process = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=environment, **hidden)
            except OSError:
                return False
            self._processes.append(process)
        _end_with_app(process)
        address, end = f"http://127.0.0.1:{port}", time.monotonic() + START_SECONDS
        while process.poll() is None and time.monotonic() < end:
            try:
                urllib.request.urlopen(f"{address}/health", timeout=5).close()
                for _ in range(self._slots):
                    self._free.put(address)
                return True
            except OSError:
                time.sleep(0.5)
        return False

    def write(self, _key, content, stop, on_start, on_text, _ask):
        """The same as writer.write, for a model on this computer. Waits until one is free."""
        on_start()  # the others need not wait: every model reads the material itself
        address = self._next(stop)
        if address is None:
            return {"text": "", "finish": "stopped", "cost": 0.0}
        try:
            request = urllib.request.Request(f"{address}/v1/chat/completions", json.dumps(content).encode(), {"Authorization": f"Bearer {self._key}", "Content-Type": "application/json"})
            with urllib.request.urlopen(request, timeout=1800) as answer:
                result = _read(answer, stop, lambda: None, on_text)
        except urllib.error.HTTPError as error:
            raise DraftError(f"The model on this computer did not accept the request (error {error.code}).") from None
        except OSError:
            if not stop.is_set():
                raise DraftError("The model on this computer stopped working. Close other programs that use the graphics card, then try again.") from None
            result = {"text": "", "finish": "stopped"}
        finally:
            self._free.put(address)
        return {"text": result["text"], "finish": "stopped" if stop.is_set() else result["finish"], "cost": 0.0}

    def _next(self, stop):
        while not stop.is_set():
            try:
                return self._free.get(timeout=0.3)
            except queue.Empty:
                continue
        return None


_job = None


def _end_with_app(process):
    """Windows ends the process together with the app, even if the app crashes. Otherwise it could keep the graphics memory."""
    global _job
    if sys.platform != "win32":
        return
    import ctypes
    from ctypes import wintypes

    class Basic(ctypes.Structure):
        _fields_ = [("a", ctypes.c_int64), ("b", ctypes.c_int64), ("LimitFlags", wintypes.DWORD), ("c", ctypes.c_size_t), ("d", ctypes.c_size_t),
                    ("e", wintypes.DWORD), ("f", ctypes.c_size_t), ("g", wintypes.DWORD), ("h", wintypes.DWORD)]

    class Extended(ctypes.Structure):
        _fields_ = [("Basic", Basic), ("io", ctypes.c_uint64 * 6), ("memory", ctypes.c_size_t * 4)]

    windows = ctypes.WinDLL("kernel32", use_last_error=True)
    windows.CreateJobObjectW.restype = wintypes.HANDLE
    windows.SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
    windows.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
    if _job is None:
        _job = windows.CreateJobObjectW(None, None)
        limits = Extended()
        limits.Basic.LimitFlags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        windows.SetInformationJobObject(_job, 9, ctypes.byref(limits), ctypes.sizeof(limits))
    windows.AssignProcessToJobObject(_job, int(process._handle))
