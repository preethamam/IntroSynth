"""Lets a model write one draft. This is the only place that spends the user's money."""
import json
import time
import urllib.error
import urllib.request

from .estimate import THINKING, TOKENS_PER_WORD, price
from .openrouter import ADDRESS

TRIES = 3
WAIT = 5.0  # seconds before the second try
SPARE = 1.5  # a draft may become this much longer than planned
LEVELS = ("google/",)  # these take no limit for thinking, only a level: with a limit, they can think until no room is left for the draft
MESSAGES = {
    401: "OpenRouter does not accept your key any more. Save a new one in the settings.",
    402: "Your OpenRouter account does not have enough credit for this draft.",
    403: "OpenRouter refused the request. Your key may have reached its spending limit, or the model may not be allowed for it.",
    404: "No company offers this model under the app's conditions: not to collect your data, and not to cost more than shown. Choose another model.",
    408: "The model took too long to answer.", 429: "The model is overloaded.", 502: "The model is not working at the moment.",
    503: "No company offers this model under the app's conditions at the moment. Try again later, or choose another model.",
}


class DraftError(Exception):
    """The message can be shown to the user."""

    def __init__(self, message, again=False, wait=0.0):
        super().__init__(message)
        self.again, self.wait = again, wait  # nothing was written yet, so another try is safe


def body(model, messages, words, sent, session, thinking=THINKING):
    read, write = price(model, sent)
    return {
        "model": model["id"], "messages": messages, "stream": True, "session_id": session,
        "max_tokens": int(words * TOKENS_PER_WORD * SPARE) + (thinking if model["thinks"] else 0),
        **({"reasoning": {"effort": "low"} if model["id"].startswith(LEVELS) else {"max_tokens": thinking}} if model["thinks"] else {}),
        # Unpublished work must not be collected, and no company may charge more than the page has shown
        "provider": {"data_collection": "deny", "max_price": {"prompt": round(read * 1e6 * 1.001, 6), "completion": round(write * 1e6 * 1.001, 6)}},
    }


def _message(code):
    return MESSAGES.get(code, f"OpenRouter answered with error {code}.")


def open_stream(key, content):
    request = urllib.request.Request(f"{ADDRESS}/chat/completions", json.dumps(content).encode(), {"Authorization": f"Bearer {key}", "Content-Type": "application/json", "User-Agent": "IntroSynth/2.0"})
    try:
        return urllib.request.urlopen(request, timeout=180)
    except urllib.error.HTTPError as error:
        try:
            wait = float(error.headers.get("Retry-After") or 0)
        except ValueError:
            wait = 0.0
        raise DraftError(_message(error.code), error.code in (408, 429, 502, 503), wait) from None
    except OSError:
        raise DraftError("OpenRouter could not be reached. Check your internet connection.", True) from None


def _read(answer, stop, on_start, on_text):
    """Read the answer as it is written. Gives {text, finish, usage}. Closing the connection early ends the work and mostly also the cost."""
    text, finish, usage, begun = [], "", {}, False
    try:
        for line in answer:
            if stop.is_set():
                return {"text": "".join(text), "finish": "stopped", "usage": usage}
            if not line.startswith(b"data:"):  # a sign of life while the model is thinking
                continue
            data = line[5:].strip()
            if data == b"[DONE]":
                break
            part = json.loads(data)
            usage = part.get("usage") or usage
            if part.get("error"):
                finish = "error"
                break
            if not begun:
                begun = True
                on_start()
            for choice in part.get("choices") or []:
                finish = choice.get("finish_reason") or finish
                if new := (choice.get("delta") or {}).get("content"):
                    text.append(new)
                    on_text("".join(text))
    except (OSError, ValueError):
        finish = "error"
    return {"text": "".join(text), "finish": finish or "error", "usage": usage}


def cost_of(key, generation, ask, wait=2.0):
    """What an answer has cost that ended early, or None. OpenRouter knows it a moment later."""
    for _ in range(3 if generation else 0):
        time.sleep(wait)
        try:
            return float(ask(f"generation?id={generation}", key)["total_cost"])
        except Exception:
            continue
    return None


def write(key, content, stop, on_start, on_text, ask, open_stream=open_stream, wait=WAIT):
    """Give {text, finish, cost}. Tries again only while nothing has been written, so that nothing is paid twice."""
    for attempt in range(1, TRIES + 1):
        try:
            answer = open_stream(key, content)
            break
        except DraftError as error:
            if not error.again or attempt == TRIES or stop.wait(min(60.0, max(error.wait, wait * 3 ** (attempt - 1)))):
                raise
    with answer:
        generation = answer.headers.get("X-Generation-Id")
        result = _read(answer, stop, on_start, on_text)
    cost = result.pop("usage").get("cost")
    return {**result, "cost": float(cost) if cost is not None else cost_of(key, generation, ask, wait=wait / 2.5)}
