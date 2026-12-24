"""Security headers for every response. vercel.json repeats the page headers, and a test keeps the two the same."""

from ..config import settings

# Extra sources for the optional voice guide. Allowed only when it is switched on.
_VOICE = {
    "script-src": "https://unpkg.com/@vapi-ai/ https://*.daily.co blob:", "connect-src": "https://*.vapi.ai wss://*.vapi.ai https://*.daily.co wss://*.daily.co",
    "style-src": "'unsafe-inline'", "media-src": "https://*.daily.co", "worker-src": "'self' blob:",
}


def page_policy(voice: bool = False) -> str:
    rules = {
        "default-src": "'self'", "script-src": "'self'", "style-src": "'self'", "font-src": "'self'", "connect-src": "'self'",
        "img-src": "'self' data: blob:", "media-src": "'self' blob:", "object-src": "'none'", "base-uri": "'none'", "form-action": "'self'", "frame-ancestors": "'none'",
    }
    if voice:
        for name, sources in _VOICE.items():
            rules[name] = (rules.get(name, "") + " " + sources).strip()
    return "; ".join(name + " " + sources for name, sources in rules.items())


API_POLICY = "default-src 'none'; frame-ancestors 'none'"
ALWAYS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "same-origin",
    "Cross-Origin-Opener-Policy": "same-origin",
    "Permissions-Policy": "camera=(self), microphone=(self), display-capture=(self), geolocation=(), payment=(), usb=()",
}
HTTPS_ONLY = "max-age=31536000"
LOCAL_HOSTS = ("127.0.0.1", "localhost", "::1")


def for_response(is_api: bool, host: str) -> dict:
    voice = bool(settings.vapi_public_key and settings.vapi_assistant_id)
    headers = {**ALWAYS, "Content-Security-Policy": API_POLICY if is_api else page_policy(voice)}
    if settings.environment in ("staging", "production") and host not in LOCAL_HOSTS:
        headers["Strict-Transport-Security"] = HTTPS_ONLY
    return headers
