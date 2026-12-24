"""She is waiting: an Ask answer gets at most ASK_SECONDS from either provider, then the checked fallback shows."""
from types import SimpleNamespace

from app import llm as L
from app.config import get_settings


def test_claude_ask_has_one_try_within_the_deadline():
    seen = {}

    class Messages:
        def create(self, **kwargs):
            seen.update(kwargs)
            return SimpleNamespace(content=[SimpleNamespace(type="tool_use", name="respond", input={"intent": "ADVICE"})])

    class Client:
        def with_options(self, **opts):
            seen["options"] = opts
            return SimpleNamespace(messages=Messages())

    c = L.ClaudeLLM("test-key", "claude-haiku-5-5", 700)
    c.client = Client()
    assert c.respond("bn", [], "hello") == {"intent": "ADVICE"}
    assert seen["options"] == {"max_retries": 0}
    assert seen["timeout"] == get_settings().ask_seconds == 12.0
    assert "temperature" not in seen


def test_gemini_ask_uses_the_ask_deadline_and_shorter_per_model_waits(monkeypatch):
    g = L.GeminiLLM("fixture-key", "gemini-flash-latest", max_tokens=100, backups=("gemini-flash-lite-latest",))
    g._no_fast = set()
    waits = []

    class R:
        status_code = 200

        def json(self):
            return {"candidates": [{"content": {"parts": [{"functionCall": {"name": "respond", "args": {"intent": "ADVICE"}}}]}}]}

    class Busy:
        status_code = 503

        def json(self):
            return {"error": {"status": "UNAVAILABLE"}}

    def post(httpx, model, body, timeout):
        waits.append((model, timeout))
        return Busy() if model == "gemini-flash-latest" else R()

    monkeypatch.setattr(g, "_post", post)
    assert g.respond("bn", [], "hello") == {"intent": "ADVICE"}
    first, second = waits[0], waits[-1]
    assert first[0] == "gemini-flash-latest" and first[1] <= 6.0           # 12 s Ask: 6 s for a model that is not last
    assert second[0] == "gemini-flash-lite-latest" and second[1] <= 12.0   # never past the Ask deadline


def test_a_model_that_keeps_timing_out_is_skipped_for_longer_each_time(monkeypatch):
    import httpx
    g = L.GeminiLLM("fixture-key", "gemini-flash-latest", max_tokens=100, backups=("gemini-flash-lite-latest",))
    g._no_fast = set()
    tried = []

    class R:
        status_code = 200

        def json(self):
            return {"candidates": [{"content": {"parts": [{"functionCall": {"name": "respond", "args": {"intent": "ADVICE"}}}]}}]}

    def post(httpx_mod, model, body, timeout):
        tried.append(model)
        if model == "gemini-flash-latest":
            raise httpx.ReadTimeout("slow")
        return R()

    monkeypatch.setattr(g, "_post", post)
    clock = [1000.0]
    monkeypatch.setattr(L.time, "monotonic", lambda: clock[0])
    g.respond("bn", [], "hello")                     # the slow model times out once: skipped for 2 minutes
    assert tried == ["gemini-flash-latest", "gemini-flash-lite-latest"]
    clock[0] += 150; tried.clear(); g.respond("bn", [], "hello")   # 2 minutes later it is tried again, and is slow again
    assert tried[0] == "gemini-flash-latest"
    clock[0] += 150; tried.clear(); g.respond("bn", [], "hello")   # now it waits 4 minutes, so the next answer skips it
    assert tried == ["gemini-flash-lite-latest"]
    assert g._strikes["gemini-flash-latest"][0] == 2
