"""Environment-driven application configuration."""

from dataclasses import dataclass
import json
import os
from pathlib import Path
import re
from typing import List, Mapping

from .ratelimit import parse_networks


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


DEFAULT_JWT_SECRET = "local-development-only-change-me"
ENVIRONMENTS = ("development", "test", "staging", "production")
_CLOUDFLARE_MODEL = "@cf/meta/llama-3.3-70b-instruct-fp8-fast"
_CLOUDFLARE_FALLBACK = "@cf/meta/llama-3.1-8b-instruct-fp8-fast"


class SettingsError(RuntimeError):
    """Lists every setting that must be fixed. Names only, because values can be secret."""


@dataclass(frozen=True)
class Settings:
    environment: str
    host: str
    port: int
    database_path: str
    jwt_secret: str
    access_token_minutes: int
    refresh_token_days: int
    llm_provider: str
    llm_api_key: str
    llm_model: str
    reviewer_model: str
    llm_fallback_model: str
    ai_timeout_seconds: int
    ai_questions_per_day: int
    llm_base_url: str
    request_rate_per_minute: int
    trusted_proxies: str
    bootstrap_admin_email: str
    bootstrap_admin_password: str
    webrtc_turn_url: str
    webrtc_turn_shared_secret: str
    tally_form_url: str
    tally_signing_secret: str
    slack_feedback_webhook: str
    airtable_pat: str
    airtable_base_id: str
    airtable_feedback_table: str
    airtable_upload_table: str
    vapi_public_key: str
    vapi_assistant_id: str
    public_url: str
    smtp_host: str
    smtp_port: int
    smtp_username: str
    smtp_password: str
    smtp_from: str
    firestore_credentials: str
    firestore_namespace: str
    file_storage_mb: int
    file_storage_per_person_mb: int


def load(env: Mapping[str, str]) -> Settings:
    """Read settings, or raise one error that names everything wrong with them."""
    problems: List[str] = []

    def text(name: str, default: str = "") -> str:
        return env.get(name, "").strip() or default

    def number(name: str, default: int, low: int, high: int) -> int:
        raw = text(name, str(default))
        if raw.isascii() and raw.isdigit() and low <= int(raw) <= high:
            return int(raw)
        problems.append("%s must be a whole number from %d to %d." % (name, low, high))
        return default

    def url(name: str, default: str = "", schemes: str = "https?") -> str:
        value = text(name, default)
        if value and not re.fullmatch("(?:%s):(?://)?[^\\s/][^\\s]*" % schemes, value):
            problems.append(name + " must be a full address.")
        return value

    environment = text("LEARNMATE_ENV", "development").lower()
    if environment not in ENVIRONMENTS:
        problems.append("LEARNMATE_ENV must be one of: " + ", ".join(ENVIRONMENTS) + ".")
    own_key = text("Learnmate_AI_API_key") or text("LLM_API_KEY")
    provider = text("LLM_PROVIDER", "openai_compatible" if own_key else "mock").lower()
    cloudflare = provider == "cloudflare"
    if provider not in ("mock", "cloudflare", "openai_compatible"):
        problems.append("LLM_PROVIDER must be mock, cloudflare, or openai_compatible.")
    account = text("CLOUDFLARE_ACCOUNT_ID")
    if account and not account.isalnum():
        problems.append("CLOUDFLARE_ACCOUNT_ID must contain only letters and digits.")
    base_url = url("LLM_BASE_URL", "https://api.openai.com/v1")
    if cloudflare:
        base_url = "https://api.cloudflare.com/client/v4/accounts/%s/ai/v1" % account if account else ""
    model = text("LLM_MODEL", _CLOUDFLARE_MODEL if cloudflare else "")
    trusted_proxies = text("TRUSTED_PROXIES")
    try:
        parse_networks(trusted_proxies)
    except ValueError:
        problems.append("TRUSTED_PROXIES must list networks such as 10.0.0.0/8, private, or cloudflare.")
    admin_email, admin_password = text("LEARNMATE_BOOTSTRAP_ADMIN_EMAIL"), env.get("LEARNMATE_BOOTSTRAP_ADMIN_PASSWORD", "")
    if bool(admin_email) != bool(admin_password):
        problems.append("Set both LEARNMATE_BOOTSTRAP_ADMIN_EMAIL and LEARNMATE_BOOTSTRAP_ADMIN_PASSWORD, or neither.")
    elif admin_password and len(admin_password) < 12:
        problems.append("LEARNMATE_BOOTSTRAP_ADMIN_PASSWORD must have at least 12 characters.")
    credentials = text("FIRESTORE_CREDENTIALS")
    if credentials:
        try:
            complete = {"project_id", "client_email", "private_key"} <= json.loads(credentials).keys()
        except (ValueError, AttributeError):
            complete = False
        if not complete:
            problems.append("FIRESTORE_CREDENTIALS must be the full JSON key of a Firebase service account.")
    namespace = text("FIRESTORE_NAMESPACE", environment)
    if not re.fullmatch(r"[a-z0-9-]{1,40}", namespace):
        problems.append("FIRESTORE_NAMESPACE may use lowercase letters, digits, and hyphens.")

    loaded = Settings(
        environment=environment, host=text("HOST", "127.0.0.1"), port=number("PORT", 8000, 1, 65535),
        database_path=text("DATABASE_PATH", str(ROOT / "data" / "learnmate.db")), jwt_secret=text("JWT_SECRET", DEFAULT_JWT_SECRET),
        access_token_minutes=number("JWT_ACCESS_EXPIRY_MINUTES", 20, 1, 1440), refresh_token_days=number("JWT_REFRESH_EXPIRY_DAYS", 14, 1, 365),
        llm_provider=provider, llm_api_key=(text("CLOUDFLARE_API_TOKEN") or text("Learnmate_AI_API_key")) if cloudflare else own_key,
        llm_model=model, reviewer_model=text("REVIEWER_MODEL", model), llm_base_url=base_url,
        llm_fallback_model=text("LLM_FALLBACK_MODEL", _CLOUDFLARE_FALLBACK if cloudflare else ""),
        ai_timeout_seconds=number("AI_TIMEOUT_SECONDS", 50, 5, 300), ai_questions_per_day=number("AI_QUESTIONS_PER_DAY", 20, 1, 100_000),
        request_rate_per_minute=number("REQUEST_RATE_PER_MINUTE", 120, 1, 100_000), trusted_proxies=trusted_proxies,
        bootstrap_admin_email=admin_email, bootstrap_admin_password=admin_password,
        webrtc_turn_url=url("WEBRTC_TURN_URL", schemes="turns?"), webrtc_turn_shared_secret=text("WEBRTC_TURN_SHARED_SECRET"),
        tally_form_url=url("TALLY_FORM_URL"), tally_signing_secret=text("TALLY_SIGNING_SECRET"),
        slack_feedback_webhook=url("SLACK_FEEDBACK_WEBHOOK"), airtable_pat=text("AIRTABLE_PAT"), airtable_base_id=text("AIRTABLE_BASE_ID"),
        airtable_feedback_table=text("AIRTABLE_FEEDBACK_TABLE", "LearnMate Feedback"), airtable_upload_table=text("AIRTABLE_UPLOAD_TABLE", "Learning Upload Index"),
        vapi_public_key=text("VAPI_PUBLIC_KEY"), vapi_assistant_id=text("VAPI_ASSISTANT_ID"),
        public_url=url("PUBLIC_URL"), smtp_host=text("SMTP_HOST"), smtp_port=number("SMTP_PORT", 587, 1, 65535),
        smtp_username=text("SMTP_USERNAME"), smtp_password=env.get("SMTP_PASSWORD", ""), smtp_from=text("SMTP_FROM"),
        firestore_credentials=credentials, firestore_namespace=namespace, file_storage_mb=number("FILE_STORAGE_MB", 700, 10, 100_000), file_storage_per_person_mb=number("FILE_STORAGE_PER_PERSON_MB", 60, 10, 100_000),
    )
    if problems:
        raise SettingsError("LearnMate cannot start:\n- " + "\n- ".join(problems))
    return loaded


def check_startup(value: Settings) -> None:
    """Stop before serving anyone else with a signing secret that is public in the source code."""
    exposed = value.environment != "development" or value.host not in ("127.0.0.1", "localhost", "::1")
    if exposed and value.jwt_secret in ("", DEFAULT_JWT_SECRET):
        raise SettingsError("LearnMate cannot start:\n- Set JWT_SECRET before starting outside local development.")


_load_local_env()
settings = load(os.environ)
