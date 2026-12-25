"""Speech in and out, for women who prefer to talk rather than type.

Live: Google Cloud Speech-to-Text (Bangla: bn-BD) and Text-to-Speech over REST with a restricted API key.
Test: Gemini free-tier transcription (made-up voice notes only). Audio is processed in memory, never stored."""
from __future__ import annotations

import base64
import re
import time
import logging
from typing import Protocol

import httpx

from .config import get_settings

log = logging.getLogger("herevo.speech")

STT_LANG = {"bn": "bn-BD", "en": "en-US", "sw": "sw-KE", "es": "es-MX"}
TTS_LANG = {"bn": "bn-IN", "en": "en-US", "sw": "sw-KE", "es": "es-US"}


class Speech(Protocol):
    def transcribe(self, audio: bytes, language: str, mime: str = "audio/ogg") -> str | None: ...

    def synthesize(self, text: str, language: str) -> bytes | None: ...


def google_audio(audio: bytes, mime: str) -> dict:
    """What Google must be told about a recording: the web app sends WAV or the browser's own WebM/MP4, Telegram OGG.
    Google reads the rate of a WAV from its own header; without the right encoding it returns nothing at all."""
    kind = (mime or "").lower()
    if audio[:4] == b"RIFF" or "wav" in kind:
        return {}  # encoding and rate are in the WAV header
    if audio[:4] == b"\x1aE\xdf\xa3" or "webm" in kind:
        return {"encoding": "WEBM_OPUS", "sampleRateHertz": 48000}
    if "mpeg" in kind or "mp3" in kind:
        return {"encoding": "MP3", "sampleRateHertz": 44100}
    return {"encoding": "OGG_OPUS", "sampleRateHertz": 48000}


class GoogleSpeech:
    STT_URL = "https://speech.googleapis.com/v1/speech:recognize"
    TTS_URL = "https://texttospeech.googleapis.com/v1/text:synthesize"

    def __init__(self, api_key: str):
        self.key = api_key

    def transcribe(self, audio: bytes, language: str, mime: str = "audio/ogg") -> str | None:
        main = STT_LANG.get(language, "bn-BD")
        config = {**google_audio(audio, mime), "languageCode": main, "enableAutomaticPunctuation": True}
        if main != "en-US":
            config["alternativeLanguageCodes"] = ["en-US"]
        body = {"config": config,
                "audio": {"content": base64.b64encode(audio).decode()}}
        try:
            r = httpx.post(self.STT_URL, params={"key": self.key}, json=body, timeout=30)
            r.raise_for_status()
            parts = [res["alternatives"][0]["transcript"] for res in r.json().get("results", []) if res.get("alternatives")]
            return " ".join(parts).strip() or None
        except (httpx.HTTPError, KeyError, ValueError) as exc:
            log.error("speech-to-text failed: %s", exc)
            return None

    def synthesize(self, text: str, language: str) -> bytes | None:
        """An OGG voice note, for Telegram."""
        return self._say(text, language, {"audioEncoding": "OGG_OPUS"})

    def speak_wav(self, text: str, language: str, voice: str = "her") -> bytes | None:
        """The read-aloud button of the web app. Google's LINEAR16 answer is a complete WAV file."""
        return self._say(text, language, {"audioEncoding": "LINEAR16", "sampleRateHertz": 24000}, voice)

    def _say(self, text: str, language: str, audio: dict, voice: str = "her") -> bytes | None:
        body = {"input": {"text": text[:1500]},
                "voice": {"languageCode": TTS_LANG.get(language, "bn-IN"), "ssmlGender": "MALE" if voice == "man" else "FEMALE"},
                "audioConfig": {**audio, "speakingRate": 0.95}}
        try:
            r = httpx.post(self.TTS_URL, params={"key": self.key}, json=body, timeout=30)
            r.raise_for_status()
            return base64.b64decode(r.json()["audioContent"])
        except (httpx.HTTPError, KeyError, ValueError) as exc:
            log.error("text-to-speech failed: %s", exc)
            return None


class GeminiSpeech:
    """Free-tier transcription for DATA_MODE=test only (made-up voice notes). No voice replies."""

    URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"

    def __init__(self, api_key: str, model: str, backups: tuple[str, ...] = ()):
        self.key = api_key.strip()
        self.model = model
        self.models = [model] + [m for m in backups if m and m != model]

    LANG_HINT = {"bn": "Bangla (Bengali)", "en": "English", "sw": "Swahili", "es": "Spanish"}

    def transcribe(self, audio: bytes, language: str, mime: str = "audio/ogg") -> str | None:
        hint = self.LANG_HINT.get(language, "Bangla (Bengali)")
        body = {"contents": [{"role": "user", "parts": [
            {"text": f"Transcribe this voice recording exactly, in the language it is spoken in (most likely {hint}), "
                     "in that language's own script. Return only the transcript, nothing else. If nobody speaks, "
                     "return nothing."},
            {"inline_data": {"mime_type": mime, "data": base64.b64encode(audio).decode()}}]}],
            "generationConfig": {"temperature": 0}}
        for model in self.models[:3]:  # an overloaded model often frees up on the next one
            try:
                r = httpx.post(self.URL.format(model=model), headers={"x-goog-api-key": self.key}, json=body, timeout=30)
                if r.status_code in (429, 500, 503, 404):
                    log.warning("gemini transcription HTTP %s on %s, trying the next model", r.status_code, model)
                    continue
                r.raise_for_status()
                parts = r.json()["candidates"][0]["content"]["parts"]
                text = " ".join(p.get("text", "") for p in parts).strip()
                return text or None
            except (httpx.HTTPError, KeyError, IndexError, ValueError) as exc:
                log.error("gemini transcription failed on %s: %s", model, type(exc).__name__)
        return None

    def synthesize(self, text: str, language: str) -> bytes | None:
        return None  # Telegram voice notes need OGG; in test mode they are answered with text

    # ---- Read-aloud for the web chat (WAV), with Gemini's text-to-speech models ----
    _tts_model: str | None = None
    TTS_FALLBACKS = ("gemini-2.5-flash-preview-tts", "gemini-2.5-flash-tts", "gemini-2.5-pro-preview-tts")

    def _tts_models(self) -> list[str]:
        """Ask Google which text-to-speech models this key can use (names change over time)."""
        if self._tts_model:
            return [self._tts_model]
        names: list[str] = []
        try:
            r = httpx.get("https://generativelanguage.googleapis.com/v1beta/models", params={"pageSize": 200},
                          headers={"x-goog-api-key": self.key}, timeout=15)
            if r.status_code == 200:
                names = [m["name"].split("/", 1)[-1] for m in r.json().get("models", []) if "tts" in m.get("name", "")]
        except (httpx.HTTPError, ValueError, KeyError) as exc:
            log.warning("could not list TTS models: %s", exc)
        names.sort(key=lambda n: ("flash" not in n, "preview" in n, n))  # flash first, stable before preview
        return names + [m for m in self.TTS_FALLBACKS if m not in names]

    def resting(self) -> bool:
        """True while every voice model has said its quota is used up; we stop asking for a while."""
        return time.monotonic() < self.__dict__.get("_rest_until", 0.0)

    # Who is speaking: HerEvo herself (a warm woman's voice), or the other person in a practice talk.
    VOICES = {"her": "Kore", "man": "Orus", "woman": "Gacrux"}

    def speak_wav(self, text: str, language: str, voice: str = "her") -> bytes | None:
        if self.resting():
            return None
        name = self.VOICES.get(voice, self.VOICES["her"])
        body = {"contents": [{"parts": [{"text": text}]}],
                "generationConfig": {"responseModalities": ["AUDIO"],
                                     "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": name}}}}}
        tried = quota = 0
        t0 = time.monotonic()
        known = self._tts_model
        for model in self._tts_models()[:4]:
            left = 25 - (time.monotonic() - t0)
            if left < 4:  # she is waiting: the phone's own voice reads it instead
                break
            tried += 1
            try:
                r = httpx.post(self.URL.format(model=model), headers={"x-goog-api-key": self.key}, json=body, timeout=min(left, 15))
            except httpx.HTTPError as exc:
                log.warning("TTS %s network %s", model, type(exc).__name__)
                continue
            if r.status_code != 200:
                log.warning("TTS %s HTTP %s %s", model, r.status_code, r.text[:200])
                quota += r.status_code == 429
                continue
            try:
                part = r.json()["candidates"][0]["content"]["parts"][0]["inlineData"]
                pcm = base64.b64decode(part["data"])
            except (KeyError, IndexError, ValueError):
                continue
            self._tts_model = model
            if pcm[:4] == b"RIFF":
                # Google now sends a whole WAV file with Content Credentials (C2PA: "Created by Google Generative
                # AI", SynthID) after the sound. Pass it on untouched: players skip the label, and the clip keeps
                # its AI provenance. Wrapping it again played the label as static at the end of every line.
                return pcm
            rate = 24000
            m = re.search(r"rate=(\d+)", part.get("mimeType", ""))
            if m:
                rate = int(m.group(1))
            return pcm_to_wav(pcm, rate)
        if known:  # the model that used to answer did not: look at all of them again next time
            self._tts_model = None
        if tried and quota == tried:
            self._rest_until = time.monotonic() + 120  # every model is out of quota: stop asking for two minutes
        return None


def clean_wav(wav: bytes) -> bytes:
    """A clip stored before the fix above is Google's WAV inside our own header: hand out the inner file."""
    if wav[:4] == b"RIFF" and wav[44:48] == b"RIFF":
        return wav[44:]
    return wav


def pcm_to_wav(pcm: bytes, rate: int = 24000) -> bytes:
    import io
    import wave
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(pcm)
    return buf.getvalue()


_speech: Speech | None = None
_checked = False


def get_speech() -> Speech | None:
    global _speech, _checked
    if not _checked:
        st = get_settings()
        if st.speech_provider == "gemini" and st.gemini_api_key:
            _speech = GeminiSpeech(st.gemini_api_key, st.gemini_model,
                                   tuple(m.strip() for m in st.gemini_backup_models.split(",")))
        elif st.speech_provider == "google" and st.google_api_key:
            _speech = GoogleSpeech(st.google_api_key)
        else:
            _speech = None
        _checked = True
    return _speech


def set_speech(s: Speech | None) -> None:  # used by tests
    global _speech, _checked
    _speech, _checked = s, True
