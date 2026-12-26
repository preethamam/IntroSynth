"""Look up references at Crossref and arXiv, and abstracts at Crossref and OpenAlex. Sends only the text of a reference, a DOI or an arXiv number,
and the contact email if the user has entered one.

Every answer is kept in the project file, so nothing is asked twice.
"""
import html
import json
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ElementTree

CROSSREF = "https://api.crossref.org/works"
ARXIV = "https://export.arxiv.org/api/query"
OPENALEX = "https://api.openalex.org/works"
FIELDS = "DOI,title,author,issued,container-title,volume,issue,page,article-number,type,publisher"
BATCH = 50
TRIES = 4
MOST_AT_ONCE = 5


class Offline(Exception):
    """The service can't be reached."""


class Service:
    """Keeps to the speed that the service allows. extra is added to every question."""

    def __init__(self, pause, **extra):
        self.pause, self.extra = pause, extra
        self.at_once = 1  # questions at the same time; the service tells us if more are allowed
        self._next = 0.0
        self._lock = threading.Lock()

    def get(self, url, **query):
        address = f"{url}?{urllib.parse.urlencode({**query, **self.extra})}"
        for attempt in range(TRIES):
            with self._lock:
                start = max(time.monotonic(), self._next)
                self._next = start + self.pause
            time.sleep(max(0.0, start - time.monotonic()))
            try:
                request = urllib.request.Request(address, headers={"User-Agent": "assimilator/2.0"})
                with urllib.request.urlopen(request, timeout=60) as answer:
                    self._read_limits(answer.headers)
                    return answer.read()
            except urllib.error.HTTPError as error:
                if error.code not in (429, 500, 502, 503, 504):
                    raise Offline(f"{error.code} {error.reason}") from error
                reason = error
            except OSError as error:
                reason = error
            time.sleep(self.pause * 2 ** (attempt + 1))
        raise Offline(str(reason))

    def _read_limits(self, headers):
        """Crossref sends its limits with every answer. They depend on whether a contact email is given."""
        try:
            self.pause = float(headers["x-rate-limit-interval"].rstrip("s")) / int(headers["x-rate-limit-limit"])
            self.at_once = max(1, min(MOST_AT_ONCE, int(headers["x-concurrency-limit"])))
        except (AttributeError, KeyError, TypeError, ValueError, ZeroDivisionError):
            pass


def plain(text):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", text or ""))).strip()


def from_crossref(item):
    """Our own form of a Crossref record."""
    issued = (item.get("issued", {}).get("date-parts") or [[None]])[0]
    first = lambda key: plain((item.get(key) or [""])[0])
    authors = [[plain(a.get("family") or a.get("name")), plain(a.get("given"))] for a in item.get("author", [])]
    return {
        "doi": item["DOI"].lower(), "arxiv": "", "title": first("title"), "authors": authors, "year": issued[0] if issued else None,
        "type": item.get("type", ""), "container": first("container-title"), "volume": item.get("volume", ""),
        "issue": item.get("issue", ""), "pages": item.get("page") or item.get("article-number", ""),
        "publisher": plain(item.get("publisher")), "source": "crossref",
    }


def from_arxiv(entry):
    text = lambda name: plain(entry.findtext(f"{{http://www.w3.org/2005/Atom}}{name}"))
    names = [plain(a.findtext("{http://www.w3.org/2005/Atom}name")) for a in entry.iter("{http://www.w3.org/2005/Atom}author")]
    authors = [[name.rpartition(" ")[2], name.rpartition(" ")[0]] for name in names]
    number = re.sub(r"v\d+$", "", text("id").rpartition("/abs/")[2])
    return {
        "doi": "", "arxiv": number, "title": text("title"), "authors": authors, "year": int(text("published")[:4]),
        "type": "preprint", "container": "arXiv", "volume": "", "issue": "", "pages": "", "publisher": "", "source": "arxiv",
    }


class Lookup:
    def __init__(self, cache, crossref=None, arxiv=None, openalex=None, stop=None, email="", online=True):
        """cache has get(key) and put(key, value). Setting the stop event ends the lookup.

        email is optional and goes only to Crossref, which gives faster service in return.
        With online=False, only saved answers are used.
        """
        self.stop = stop
        self.online = online
        self.cache = cache
        self.crossref = crossref or Service(1.0, **({"mailto": email} if email else {}))
        self.arxiv = arxiv or Service(3.0)
        self.openalex = openalex or Service(0.2)

    def _check_stop(self):
        if self.stop and self.stop.is_set():
            raise Offline("stopped by the user")

    def _many(self, kind, names, ask):
        """Records for many DOIs or arXiv numbers, with None for the unknown ones."""
        names = list(dict.fromkeys(names))
        found = {name: self.cache.get(f"{kind}:{name}") for name in names}
        missing = [name for name in names if found[name] is None] if self.online else []
        for i in range(0, len(missing), BATCH):
            self._check_stop()
            part = missing[i:i + BATCH]
            records = ask(part)
            for name in part:
                self.cache.put(f"{kind}:{name}", records.get(name, {}))
                found[name] = records.get(name, {})
        return {name: record for name, record in found.items() if record}

    def by_doi(self, dois):
        def ask(part):
            query = ",".join(f"doi:{doi}" for doi in part)
            answer = json.loads(self.crossref.get(CROSSREF, filter=query, rows=BATCH, select=FIELDS))
            return {item["DOI"].lower(): from_crossref(item) for item in answer["message"]["items"]}

        return self._many("doi", [doi for doi in dois if doi and "," not in doi], ask)

    def by_arxiv(self, numbers):
        def ask(part):
            tree = ElementTree.fromstring(self.arxiv.get(ARXIV, id_list=",".join(part), max_results=BATCH))
            records = map(from_arxiv, tree.iter("{http://www.w3.org/2005/Atom}entry"))
            return {record["arxiv"]: record for record in records}

        return self._many("arxiv", [number for number in numbers if number], ask)

    def cited_by(self, dois):
        """The DOIs in the reference lists that the publishers of these papers gave to Crossref."""
        def ask(part):
            query = ",".join(f"doi:{doi}" for doi in part)
            answer = json.loads(self.crossref.get(CROSSREF, filter=query, rows=BATCH, select="DOI,reference"))
            return {
                item["DOI"].lower(): {"dois": [r["DOI"].lower() for r in item.get("reference", []) if r.get("DOI")]}
                for item in answer["message"]["items"]
            }

        return [doi for record in self._many("refs", [doi for doi in dois if "," not in doi], ask).values() for doi in record["dois"]]

    def abstracts(self, dois):
        """{DOI: abstract} of the works whose abstract is freely available. A service that can't be reached is left out."""
        def ask_openalex(part):
            answer = json.loads(self.openalex.get(OPENALEX, filter="doi:" + "|".join(part), select="doi,abstract_inverted_index", **{"per-page": BATCH}))
            found = {}
            for item in answer["results"]:
                words = sorted((place, word) for word, places in (item["abstract_inverted_index"] or {}).items() for place in places)
                found[item["doi"].partition("doi.org/")[2].lower()] = {"text": " ".join(word for _, word in words)}
            return found

        def ask_crossref(part):
            query = ",".join(f"doi:{doi}" for doi in part)
            answer = json.loads(self.crossref.get(CROSSREF, filter=query, rows=BATCH, select="DOI,abstract"))
            return {item["DOI"].lower(): {"text": plain(item.get("abstract"))} for item in answer["message"]["items"]}

        dois = [doi for doi in dois if doi and "," not in doi and "|" not in doi]
        found = {}
        for kind, ask in (("abstract openalex", ask_openalex), ("abstract crossref", ask_crossref)):
            try:
                records = self._many(kind, [doi for doi in dois if doi not in found], ask)
            except Offline:
                continue
            found.update({doi: record["text"] for doi, record in records.items() if record["text"]})
        return found

    def search(self, text):
        """The three records at Crossref that are most like a printed reference."""
        text = re.sub(r"https?:\S+|\[(?:CrossRef|PubMed|Google Scholar|Online)\]", " ", text, flags=re.I)
        text = re.sub(r"\s+", " ", text).strip()[:350]
        saved = self.cache.get(f"search:{text}")
        if saved is None:
            if not self.online:
                return []
            self._check_stop()
            answer = json.loads(self.crossref.get(CROSSREF, **{"query.bibliographic": text}, rows=3, select=FIELDS))
            saved = [from_crossref(item) for item in answer["message"]["items"]]
            self.cache.put(f"search:{text}", saved)
        return saved
