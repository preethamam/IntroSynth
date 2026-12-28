"""The connection to OpenRouter. The user's key is kept in the password store of the operating system, never in a file."""
import json
import threading
import time
import urllib.error
import urllib.request

ADDRESS = "https://openrouter.ai/api/v1"
SERVICE, USER = "IntroSynth", "OpenRouter"
KEEP = 3600  # seconds to keep the list of models
LEAST_CONTEXT = 100_000
FRONTIER = 15  # points of quality below the best model that still count as frontier


class OpenRouterError(Exception):
    """The message can be shown to the user."""


def ask(path, key=None):
    headers = {"User-Agent": "IntroSynth/2.0", **({"Authorization": f"Bearer {key}"} if key else {})}
    try:
        with urllib.request.urlopen(urllib.request.Request(f"{ADDRESS}/{path}", headers=headers), timeout=30) as answer:
            return json.loads(answer.read())["data"]
    except urllib.error.HTTPError as error:
        if error.code in (401, 403):
            raise OpenRouterError("OpenRouter does not accept this key. Copy the whole key and try again.") from None
        raise OpenRouterError(f"OpenRouter answered with error {error.code}. Try again later.") from None
    except (OSError, ValueError, KeyError):
        raise OpenRouterError("OpenRouter could not be reached. Check your internet connection.") from None


def _model(item):
    """Our own form of a model, or None if it can't write drafts."""
    try:
        pricing = item["pricing"]
        first = {"from": 0, "read": float(pricing["prompt"]), "write": float(pricing["completion"])}
        more = [{"from": step["min_prompt_tokens"], "read": float(step.get("prompt", first["read"])), "write": float(step.get("completion", first["write"]))}
                for step in pricing.get("overrides") or [] if "min_prompt_tokens" in step]
        if item["architecture"]["output_modalities"] != ["text"] or ":" in item["id"] or first["read"] <= 0 or first["write"] <= 0 or item["context_length"] < LEAST_CONTEXT:
            return None
        quality = ((item.get("benchmarks") or {}).get("artificial_analysis") or {}).get("intelligence_index")
        if not quality:  # nobody has measured it, so it can't be ranked
            return None
        return {"id": item["id"], "name": item["name"], "quality": quality, "context": item["context_length"], "prices": sorted([first, *more], key=lambda step: step["from"]),
                "thinks": "reasoning" in (item.get("supported_parameters") or [])}
    except (KeyError, TypeError, ValueError):
        return None


class Models:
    """The models with their prices and measured quality, as OpenRouter publishes them, the best first. No key is needed for this.

    The quality is the Intelligence Index of Artificial Analysis. It is a general measure: no current one ranks models by how well they write introductions.
    """

    def __init__(self, ask=ask):
        self._ask, self._known, self._until, self._lock = ask, [], 0.0, threading.Lock()

    def all(self):
        with self._lock:
            if time.monotonic() >= self._until:
                found = [model for model in map(_model, self._ask("models")) if model]
                best = max((model["quality"] for model in found), default=0)
                self._known = [{**model, "frontier": model["quality"] >= best - FRONTIER} for model in sorted(found, key=lambda model: (-model["quality"], model["name"].lower()))]
                self._until = time.monotonic() + KEEP
            return self._known


def _store():
    import keyring

    return keyring


def saved_key():
    try:
        return _store().get_password(SERVICE, USER) or ""
    except Exception:  # this computer has no password store
        return ""


def save_key(key):
    """Check the key with OpenRouter, which costs nothing, and save it."""
    ask("key", key)
    try:
        _store().set_password(SERVICE, USER, key)
    except Exception as error:
        raise OpenRouterError("This computer has no password store where the key can be kept safely.") from error


def forget_key():
    try:
        _store().delete_password(SERVICE, USER)
    except Exception:
        pass  # there was none
