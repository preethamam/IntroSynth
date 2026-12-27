"""Downloads a large file: continues after an interruption, and checks that the file is complete."""
import hashlib
import urllib.error
import urllib.request

TRIES = 6


class DownloadError(Exception):
    pass


def part_of(target):
    """The file that holds what has arrived so far."""
    return target.with_name(target.name + ".part")


def download(file, target, stop):
    """file: {url, sha256}. stop: an event that ends the download; what has arrived is kept."""
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.is_file() and sha256(target) == file["sha256"]:
        return
    part, problem = part_of(target), None
    for number in range(TRIES):
        if number and stop.wait(2 * number) or stop.is_set():
            raise DownloadError("Stopped")
        try:
            _fetch(file["url"], part, stop)
            if sha256(part) == file["sha256"]:
                part.replace(target)
                return
            part.unlink()
            problem = "the file arrived damaged"
        except OSError as error:  # also every network error
            problem = error
    raise DownloadError(f"A download from {file['url'].split('/')[2]} did not work: {problem}")


def _fetch(url, part, stop):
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
            if stop.is_set():
                raise DownloadError("Stopped")
            file.write(block)
        if answer.length:  # bytes that were announced but did not arrive
            raise OSError("the connection was interrupted")


def sha256(path):
    with open(path, "rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()
