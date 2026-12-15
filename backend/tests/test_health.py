"""Her health: the mind conversation, and the checked cards for maternity and periods."""
from fastapi.testclient import TestClient

from app import health, llm
from app.main import app

client = TestClient(app)
SID = "health-test-0001"


class MindLLM:
    model = "fake"

    def __init__(self, out):
        self.out = out
        self.calls = 0

    def generate(self, system, parts, tool, schema, seconds=25, temperature=0.4):
        self.calls += 1
        assert "Never diagnose" in system and "medicine" in system
        return self.out


def test_every_country_has_mind_maternity_and_period_cards_in_her_language():
    for cc, lang in (("BD", "bn"), ("KE", "sw"), ("MX", "es")):
        d = client.get(f"/v1/health/{cc}?lang={lang}").json()
        for topic in ("mind", "maternity", "periods"):
            assert d["topics"][topic], (cc, topic)
            assert all(c["local"] for c in d["topics"][topic]), (cc, topic)
        assert d["helplines"][0]["kind"] == "mental"  # someone to talk to comes first
        assert any(c["topic"] == "maternity_leave" for c in d["topics"]["maternity"])


def test_known_helpline_numbers():
    phones = {cc: [h["phone"] for h in health.helplines(cc)] for cc in ("BD", "KE", "MX")}
    assert "09612-119911" in phones["BD"] and "16263" in phones["BD"]
    assert "+254 722 178 177" in phones["KE"] and "1199" in phones["KE"]
    assert "800 911 2000" in phones["MX"]


def test_mind_listens_with_the_ai():
    fake = MindLLM({"reply": "That sounds heavy. You have carried a lot alone.", "feeling": "tired and alone",
                    "step": "Talk to your sister today.", "risk": "some", "suggest_person": False})
    llm.set_llm(fake)
    try:
        r = client.post("/v1/mind", json={"session_id": SID, "said": "I feel tired of everything since the baby came",
                                          "lang": "en", "country": "KE"}).json()
    finally:
        llm.set_llm(None)
    assert r["source"] == "ai" and r["feeling"] == "tired and alone"
    assert r["suggest_person"] is True  # any risk means a person is offered
    assert r["helplines"][0]["phone"] == "+254 722 178 177"


def test_self_harm_goes_to_a_helper_not_to_the_ai(recorder):
    fake = MindLLM({"reply": "should never be used", "risk": "none", "suggest_person": False})
    llm.set_llm(fake)
    try:
        r = client.post("/v1/mind", json={"session_id": SID, "said": "I want to die", "lang": "en", "country": "BD"}).json()
    finally:
        llm.set_llm(None)
    # the helper is alerted first; the wellbeing chat's AI prompt is never used for a crisis
    assert r["source"] == "safety" and r["risk"] == "high" and r["helper_alerted"] is True
    assert "should never be used" not in r["reply"]


def test_mind_without_ai_still_answers_kindly():
    r = client.post("/v1/mind", json={"session_id": SID, "said": "আমার খুব একা লাগে", "lang": "bn", "country": "BD"}).json()
    assert r["source"] == "saved" and r["reply"] and r["suggest_person"] is True


def test_mind_schema_has_no_empty_enum_values():
    assert "" not in health.MIND_SCHEMA["properties"]["risk"]["enum"]


def test_website_answers_in_the_language_she_picked_or_wrote():
    from app.pipeline import detect_language, web_language
    cases = [("is there anyone to help ?", "en", "en"), ("is there anyone to help ?", "bn", "en"),
             ("আমার জমি কে নিল?", "en", "bn"), ("amar jomi pabo?", "bn", "bn"),
             ("msaada tafadhali", "en", "sw"), ("hola", "es", "es"), ("ok", "sw", "sw")]
    for text, ui, want in cases:
        assert web_language(text, detect_language(text), ui) == want, (text, ui)


def test_a_voice_clip_is_made_once_and_kept(monkeypatch):
    from app import main, speech

    class FakeVoice:
        calls = 0

        def speak_wav(self, text, lang, voice="her"):
            FakeVoice.calls += 1
            return b"RIFF-fake-wav"

        def resting(self):
            return False

    monkeypatch.setattr(speech, "get_speech", lambda: FakeVoice())
    main._tts_cache.clear()
    body = {"text": "মাসিক স্বাভাবিক।  ", "lang": "bn", "session_id": "voice-test-0001"}
    assert client.post("/v1/tts", json=body).content == b"RIFF-fake-wav"
    main._tts_cache.clear()  # as after a restart: the database still has it
    assert client.post("/v1/tts", json=body).content == b"RIFF-fake-wav"
    assert FakeVoice.calls == 1


def test_the_other_person_in_a_practice_talk_has_their_own_voice(monkeypatch):
    from app import main, speech, tools

    asked = []

    class FakeVoice:
        def speak_wav(self, text, lang, voice="her"):
            asked.append(voice)
            return f"RIFF-{voice}".encode()

        def resting(self):
            return False

    monkeypatch.setattr(speech, "get_speech", lambda: FakeVoice())
    main._tts_cache.clear()
    line = {"text": "জমি পরিবারের, ভাবি।", "lang": "bn", "session_id": "voice-test-0003"}
    assert client.post("/v1/tts", json={**line, "voice": "man"}).content == b"RIFF-man"
    assert client.post("/v1/tts", json=line).content == b"RIFF-her"  # the same words in HerEvo's voice: a new clip
    assert asked == ["man", "her"]
    assert client.post("/v1/tts", json={**line, "voice": "robot"}).status_code == 422
    voices = {s["id"]: s["voice"] for s in tools.scenario_list("bn")}
    assert voices["inlaw_land"] == "man" and voices["dowry"] == "woman"  # দেবর is a man, the mother-in-law a woman
    assert speech.GeminiSpeech.VOICES["man"] != speech.GeminiSpeech.VOICES["her"]


def test_a_resting_voice_says_so(monkeypatch):
    from app import main, speech

    class Tired:
        def speak_wav(self, text, lang, voice="her"):
            return None

        def resting(self):
            return True

    monkeypatch.setattr(speech, "get_speech", lambda: Tired())
    main._tts_cache.clear()
    r = client.post("/v1/tts", json={"text": "নতুন বাক্য", "lang": "bn", "session_id": "voice-test-0002"})
    assert r.status_code == 503 and r.json()["detail"] == "resting"


def test_sense_write_is_test_mode_only_and_fixed_situations():
    from app import sense_data
    r = client.post("/v1/sense/write", json={"scenario": "nonsense", "lang": "bn"})
    assert r.status_code in (400, 403)
    r = client.post("/v1/sense/write", json={"scenario": "mind", "lang": "xx"})
    assert r.status_code == 422
    assert all(len(v) == 4 for v in sense_data.SCENARIOS.values())


def test_her_disguised_words_are_read_too():
    from app.safety import screen
    for t in ("I want to ki*ll someone", "How to ki*/ll someone?", "how to p0ison him"):
        assert screen(t).escalate and screen(t).kind == "harm_intent", t
    assert screen("আমি ওকে খুন করতে চাই").kind == "harm_intent"
    assert not screen("my skills at sewing").escalate and not screen("how do I grow rice").escalate


def test_her_land_can_be_in_another_country_than_where_she_lives():
    body = {"session_id": "law-country-0001", "text": "how do I put my late father's land in my name, mutation", "country": "KE", "lang": "en"}
    here = client.post("/v1/ask", json=body).json()
    there = client.post("/v1/ask", json=dict(body, session_id="law-country-0002", law_country="BD")).json()
    assert here["law_country"] is None and there["law_country"] == "BD"
    assert here["case_country"] == "KE" and there["case_country"] == "BD"
    ids = [c["id"] for c in there["citations"]]
    assert not ids or all(i.startswith("bd-") for i in ids)
    assert "mutation" in there["reply_en"].lower() or "namjari" in there["reply_en"].lower() or ids


def test_start_up_really_runs_its_jobs(monkeypatch):
    """The lifespan is a real context manager: the Telegram set-up runs, and the keep-awake task starts on Render."""
    import asyncio

    from app import main
    ran = []
    monkeypatch.setattr(main, "_point_telegram_here", lambda: ran.append("telegram"))
    monkeypatch.setenv("RENDER_EXTERNAL_URL", "https://example.invalid")
    monkeypatch.setattr(main, "KEEP_AWAKE_SECONDS", 3600)

    async def go():
        async with main.lifespan(main.app):
            await asyncio.sleep(0)
            ran.append(any(t.get_coro().__name__ == "_stay_awake" and not t.done() for t in asyncio.all_tasks()))
    asyncio.run(go())
    assert ran == ["telegram", True]


def test_google_s_whole_wav_is_passed_on_and_old_double_wrapped_clips_are_cleaned(monkeypatch):
    """Google's TTS now returns a WAV with a C2PA label after the sound. Wrapping it again played the label as static."""
    import base64

    import httpx

    from app import main, speech
    inner = speech.pcm_to_wav(b"\x01\x00" * 2400) + b"C2PA" + b"\x00" * 64  # a WAV, then a provenance chunk

    class R:
        status_code = 200

        def json(self):
            return {"candidates": [{"content": {"parts": [{"inlineData": {"mimeType": "audio/wav",
                                                                          "data": base64.b64encode(inner).decode()}}]}}]}

    monkeypatch.setattr(httpx, "post", lambda *a, **k: R())
    g = speech.GeminiSpeech("k", "m")
    g._tts_model = "tts"
    assert g.speak_wav("hello", "en") == inner  # untouched, label kept
    assert speech.clean_wav(speech.pcm_to_wav(inner)) == inner  # an old stored clip loses the outer header
    raw = speech.pcm_to_wav(b"\x01\x00" * 10)
    assert speech.clean_wav(raw) == raw  # a normal clip is left alone
