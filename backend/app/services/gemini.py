"""Small client for the Gemini REST API."""

import httpx

from .. import config

URL = "https://generativelanguage.googleapis.com/v1beta/models/{}:generateContent"
# Tried in order, since a model is sometimes too busy to answer. The light model
# goes first: it replied in seconds where the larger one took over half a minute.
MODELS = ["gemini-3.5-flash-lite", "gemini-3.5-flash", "gemini-3.8-flash"]


class AIError(RuntimeError):
    pass


class Busy(AIError):
    pass


def models() -> list[str]:
    chosen = config.get("GEMINI_MODEL")
    return [chosen] if chosen else MODELS


def generate(model: str, body: dict) -> dict:
    """One request. Returns the model's reply content."""
    key = config.get("GEMINI_API_KEY", "GEMINI_KEY")
    if not key:
        raise AIError("No Gemini key found. Add GEMINI_KEY to the .env file.")
    try:
        response = httpx.post(URL.format(model), headers={"x-goog-api-key": key}, json=body, timeout=60)
    except httpx.HTTPError:
        raise Busy("Could not reach Gemini.")
    if response.status_code in (404, 429, 500, 503):
        raise Busy("Gemini is busy or over its usage limit. Try again shortly.")
    if response.status_code != 200:
        raise AIError(f"Gemini refused the request (status {response.status_code}). Check the key.")
    try:
        content = response.json()["candidates"][0]["content"]
        content["parts"]
    except (KeyError, IndexError, ValueError):
        raise AIError("Gemini returned no answer.")
    return content


def with_fallback(task):
    """Run task(model) with each model until one is not busy."""
    for model in models():
        try:
            return task(model), model
        except Busy as error:
            last = error
    raise last
