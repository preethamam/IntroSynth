"""Look up references at Crossref and arXiv. Sends only the text of a reference, a DOI or an arXiv number.

Every answer is kept in the project file, so nothing is asked twice.
"""
import html
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ElementTree

CROSSREF = "https://api.crossref.org/works"
ARXIV = "https://export.arxiv.org/api/query"
FIELDS = "DOI,title,author,issued,container-title,volume,issue,page,article-number,type,publisher"
BATCH = 50
TRIES = 4


class Offline(Exception):
    """The service can't be reached."""


class Service:
    """One request at a time, with the pause that the service asks for."""

    def __init__(self, pause):
        self.pause, self.last = pause, 0.0

    def get(self, url, **query):
        address = f"{url}?{urllib.parse.urlencode(query)}"
        for attempt in range(TRIES):
            time.sleep(max(0.0, self.last + self.pause - time.monotonic()))
            self.last = time.monotonic()
            try:
                request = urllib.request.Request(address, headers={"User-Agent": "assimilator/2.0"})
                with urllib.request.urlopen(request, timeout=60) as answer:
                    return answer.read()
            except urllib.error.HTTPError as error:
                if error.code not in (429, 500, 502, 503, 504):
                    raise Offline(f"{error.code} {error.reason}") from error
                reason = error
            except OSError as error:
                reason = error
            time.sleep(self.pause * 2 ** (attempt + 1))
        raise Offline(str(reason))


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
    def __init__(self, cache, crossref=None, arxiv=None):
        """cache has get(key) and put(key, value)."""
        self.cache = cache
        self.crossref = crossref or Service(1.0)
        self.arxiv = arxiv or Service(3.0)

    def _many(self, kind, names, ask):
        """Records for many DOIs or arXiv numbers, with None for the unknown ones."""
        names = list(dict.fromkeys(names))
        found = {name: self.cache.get(f"{kind}:{name}") for name in names}
        missing = [name for name in names if found[name] is None]
        for i in range(0, len(missing), BATCH):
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

    def search(self, text):
        """The three records at Crossref that are most like a printed reference."""
        text = re.sub(r"https?:\S+|\[(?:CrossRef|PubMed|Google Scholar|Online)\]", " ", text, flags=re.I)
        text = re.sub(r"\s+", " ", text).strip()[:350]
        saved = self.cache.get(f"search:{text}")
        if saved is None:
            answer = json.loads(self.crossref.get(CROSSREF, **{"query.bibliographic": text}, rows=3, select=FIELDS))
            saved = [from_crossref(item) for item in answer["message"]["items"]]
            self.cache.put(f"search:{text}", saved)
        return saved
