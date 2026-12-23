"""Settings, read from environment variables (see .env.example). Secrets never live in code."""
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict

# Providers whose free tier may use submitted content to improve their products. They are allowed in
# DATA_MODE=test only, with made-up messages; never with real women's data.
FREE_TIER_PROVIDERS = {"gemini"}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # "test": building and demoing with made-up messages; users are told not to share real information.
    # "live": real women. Only providers that do not train on our data are allowed.
    data_mode: str = "test"
    # Set GEMINI_PAID_TIER=1 only once billing is on for the Gemini key's Google project: Google's paid tier does not
    # use submitted content to improve its products, so real women's messages may then go to Gemini.
    gemini_paid_tier: bool = False

    # Database (Supabase / any Postgres with the pgvector extension)
    database_url: str = "postgresql://herevo:herevo@localhost:5432/herevo"

    # Which model answers: "claude" (live and test) or "gemini" (free tier, test only)
    llm_provider: str = "claude"

    # Claude
    anthropic_api_key: str = ""
    claude_model: str = "claude-haiku-5-5"
    claude_max_tokens: int = 700

    # Gemini free tier (Google AI Studio key) - test mode only
    gemini_api_key: str = ""
    gemini_model: str = "gemini-flash-latest"
    # Tried in order when the main model is overloaded, rate-limited or retired.
    gemini_backup_models: str = "gemini-flash-lite-latest,gemini-3.1-flash-lite,gemini-3.5-flash-lite,gemini-3.5-flash"  # 2.5-flash: retired for new users (404, 14 Dec 2026)

    # Embeddings: "voyage" in production, "hash" for offline tests and local dev
    embeddings_provider: str = "hash"
    voyage_api_key: str = ""
    voyage_model: str = "voyage-4"
    embedding_dim: int = 1024

    # Retrieval
    top_k: int = 5

    # She is waiting: the longest an Ask answer may take before HerEvo shows its checked fallback instead.
    # The 30 days to 14 Dec 2026 (test mode, 25 s limit) had a median of 4.6 s but a p90 of 18.1 s. Watch the
    # fallback count in /v1/command after changing it.
    ask_seconds: float = 12.0

    # Telegram
    telegram_bot_token: str = ""
    telegram_webhook_secret: str = "change-me"
    helper_chat_id: str = ""  # Telegram chat id of the trained human helper (or a helpers' group)

    # Speech: "google" (Cloud Speech-to-Text + Text-to-Speech, needs billing) or "gemini" (free tier,
    # transcription only, test mode only)
    speech_provider: str = "google"
    google_api_key: str = ""
    voice_replies: bool = True  # also answer voice notes with a voice note (google only)
    max_voice_seconds: int = 60

    # Privacy: salt for hashing user ids (never store raw phone numbers or Telegram ids)
    id_salt: str = "change-me-too"
    # Key for the fingerprint of her phone number or email (login by phone). Set it as an environment secret so the
    # key is not in the same database as the fingerprints. Empty: the old key kept in the database is used.
    contact_key: str = ""

    default_country: str = "BD"
    packs_dir: str = "../data/packs"

    @property
    def is_test(self) -> bool:
        return self.data_mode != "live"


class UnsafeConfiguration(RuntimeError):
    pass


def check_safe(s: "Settings") -> None:
    """Refuse to run real users through a provider that may train on their messages."""
    if s.data_mode not in ("test", "live"):
        raise UnsafeConfiguration("DATA_MODE must be 'test' or 'live'")
    if s.data_mode == "live":
        free = FREE_TIER_PROVIDERS - ({"gemini"} if s.gemini_paid_tier else set())
        bad = {s.llm_provider, s.speech_provider} & free
        if bad:
            raise UnsafeConfiguration(
                f"DATA_MODE=live cannot use free-tier provider(s) {sorted(bad)}: their terms allow using submitted "
                "content to improve their products. Turn on billing for the Gemini key and set GEMINI_PAID_TIER=1, or use "
                "LLM_PROVIDER=claude and SPEECH_PROVIDER=google for real users.")
        # The defaults below are printed in this public repository: with them anyone could post to the webhook as
        # Telegram, or work out which user id belongs to which phone.
        weak = [env for env, value, default in (("ID_SALT", s.id_salt, "change-me-too"),
                                                ("TELEGRAM_WEBHOOK_SECRET", s.telegram_webhook_secret, "change-me"))
                if value.strip() in ("", default) and (env == "ID_SALT" or s.telegram_bot_token)]
        if weak:
            raise UnsafeConfiguration(f"DATA_MODE=live needs its own secret for {', '.join(weak)}: the default is public.")


@lru_cache
def get_settings() -> Settings:
    s = Settings()
    check_safe(s)
    return s
