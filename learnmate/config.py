"""Environment-driven application configuration."""

from dataclasses import dataclass
import os
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent


def _load_local_env() -> None:
    """Load a simple project .env file without overriding real environment values."""
    env_path = ROOT / ".env"
    if not env_path.exists():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key, value = key.strip(), value.strip().strip("\"'")
        if key:
            os.environ.setdefault(key, value)


_load_local_env()

_LLM_PROVIDER = os.getenv("LLM_PROVIDER", "openai_compatible" if (os.getenv("Learnmate_AI_API_key") or os.getenv("LLM_API_KEY")) else "mock").lower()
_CLOUDFLARE_ACCOUNT = os.getenv("CLOUDFLARE_ACCOUNT_ID", "").strip()
_CLOUDFLARE_BASE = ("https://api.cloudflare.com/client/v4/accounts/" + _CLOUDFLARE_ACCOUNT + "/ai/v1") if _CLOUDFLARE_ACCOUNT else ""

DEFAULT_JWT_SECRET = "local-development-only-change-me"


@dataclass(frozen=True)
class Settings:
    environment: str = os.getenv("LEARNMATE_ENV", "development")
    host: str = os.getenv("HOST", "127.0.0.1")
    port: int = int(os.getenv("PORT", "8000"))
    database_path: str = os.getenv("DATABASE_PATH", str(ROOT / "data" / "learnmate.db"))
    jwt_secret: str = os.getenv("JWT_SECRET", DEFAULT_JWT_SECRET)
    access_token_minutes: int = int(os.getenv("JWT_ACCESS_EXPIRY_MINUTES", "20"))
    refresh_token_days: int = int(os.getenv("JWT_REFRESH_EXPIRY_DAYS", "14"))
    llm_provider: str = _LLM_PROVIDER
    llm_api_key: str = (os.getenv("CLOUDFLARE_API_TOKEN") or os.getenv("Learnmate_AI_API_key", "")) if _LLM_PROVIDER == "cloudflare" else (os.getenv("Learnmate_AI_API_key") or os.getenv("LLM_API_KEY", ""))
    llm_model: str = os.getenv("LLM_MODEL", "") or ("@cf/meta/llama-3.3-70b-instruct-fp8-fast" if _LLM_PROVIDER == "cloudflare" else "")
    reviewer_model: str = os.getenv("REVIEWER_MODEL", "") or os.getenv("LLM_MODEL", "") or ("@cf/meta/llama-3.3-70b-instruct-fp8-fast" if _LLM_PROVIDER == "cloudflare" else "")
    llm_base_url: str = _CLOUDFLARE_BASE if _LLM_PROVIDER == "cloudflare" else os.getenv("LLM_BASE_URL", "https://api.openai.com/v1")
    request_rate_per_minute: int = int(os.getenv("REQUEST_RATE_PER_MINUTE", "120"))
    trusted_proxies: str = os.getenv("TRUSTED_PROXIES", "")
    bootstrap_admin_email: str = os.getenv("LEARNMATE_BOOTSTRAP_ADMIN_EMAIL", "")
    bootstrap_admin_password: str = os.getenv("LEARNMATE_BOOTSTRAP_ADMIN_PASSWORD", "")
    webrtc_turn_url: str = os.getenv("WEBRTC_TURN_URL", "")
    webrtc_turn_shared_secret: str = os.getenv("WEBRTC_TURN_SHARED_SECRET", "")
    tally_form_url: str = os.getenv("TALLY_FORM_URL", "")
    tally_signing_secret: str = os.getenv("TALLY_SIGNING_SECRET", "")
    slack_feedback_webhook: str = os.getenv("SLACK_FEEDBACK_WEBHOOK", "")
    airtable_pat: str = os.getenv("AIRTABLE_PAT", "")
    airtable_base_id: str = os.getenv("AIRTABLE_BASE_ID", "")
    airtable_feedback_table: str = os.getenv("AIRTABLE_FEEDBACK_TABLE", "LearnMate Feedback")
    airtable_upload_table: str = os.getenv("AIRTABLE_UPLOAD_TABLE", "Learning Upload Index")
    vapi_public_key: str = os.getenv("VAPI_PUBLIC_KEY", "")
    vapi_assistant_id: str = os.getenv("VAPI_ASSISTANT_ID", "")


def check_startup(value: Settings) -> None:
    """Stop before serving anyone else with a signing secret that is public in the source code."""
    exposed = value.environment != "development" or value.host not in ("127.0.0.1", "localhost", "::1")
    if exposed and value.jwt_secret in ("", DEFAULT_JWT_SECRET):
        raise RuntimeError("Set JWT_SECRET before starting outside local development.")


settings = Settings()
