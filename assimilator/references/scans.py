"""Read the reference lists of scanned papers with a reader, because their PDFs store no usable text."""
import queue
import threading

from ..extraction.cleanup import clean
from ..readers import choose_reader, devices
from ..readers.client import ReaderClient, ReaderError, ReaderStopped
from ..settings import free_memory_mb
from .bibliography import HEADING, Line, split_entries

STEP = 4  # pages at a time, from the last page backwards
MOST_PAGES = 16


def entries_from_markdown(markdown):
    """The entries after the last reference heading, or None if there is no heading."""
    texts = [line.strip().strip("#* ").strip() for line in clean(markdown)[0].split("\n") if line.strip()]
    starts = [i for i, text in enumerate(texts) if HEADING.match(text)]
    if not starts:
        return None
    return split_entries([Line(1, 0, -10 * i, -10 * i - 8, text) for i, text in enumerate(texts[starts[-1] + 1:])])


def read_one(client, path, pages):
    """Read backwards until the heading of the list appears."""
    markdown, last = "", pages
    while last > 0 and pages - last < MOST_PAGES:
        first = max(1, last - STEP + 1)
        markdown = f"{client.read(path, first, last)}\n\n{markdown}"
        entries = entries_from_markdown(markdown)
        if entries is not None:
            return entries
        last = first - 1
    return []


def read_scans(papers, settings, log=None, make_client=ReaderClient):
    """papers: [(path, number of pages)]. Return {path: entries}. A paper that can't be read gets no entries."""
    found = {path: [] for path, _ in papers}
    gpus = settings.usable_gpus()
    reader = choose_reader("auto", True, settings.has_paddle(bool(gpus)), bool(gpus))
    waiting = queue.SimpleQueue()
    for paper in papers:
        waiting.put(paper)

    def work(place):
        client = None
        try:
            while True:
                try:
                    path, pages = waiting.get_nowait()
                except queue.Empty:
                    return
                try:
                    client = client or make_client(reader, settings, place, log)
                    found[path] = read_one(client, path, pages)
                except ReaderError as error:
                    if isinstance(error, ReaderStopped):
                        if client:
                            client.kill()
                        client = None
        finally:
            if client:
                client.close()

    threads = [threading.Thread(target=work, args=(place,)) for place in devices(reader, gpus, len(papers), settings.threads(), free_memory_mb())]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    return found
