"""Authentication policy for remotely exposed AutoClip deployments."""


def web_auth_required(setting: str | None, is_railway: bool) -> bool:
    """Require web/API auth on Railway regardless of overrides; opt-in locally."""
    if is_railway:
        return True
    return (setting or "").strip().lower() in {"1", "true", "yes", "on"}
