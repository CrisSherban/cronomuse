"""Environment-based configuration and fail-fast validation for CronoMuse."""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass, field
from urllib.parse import urlparse
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from dotenv import find_dotenv, load_dotenv

MIN_BEARER_TOKEN_LENGTH = 24
_VALID_LOG_LEVELS = frozenset({"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"})
VALID_TOOL_PROFILES = frozenset({"full", "core", "safe", "read-only"})


class ConfigurationError(ValueError):
    """Raised when required server configuration is missing or invalid."""


@dataclass(frozen=True, slots=True)
class Settings:
    """Validated runtime settings for the CronoMuse server."""

    cronometer_username: str
    cronometer_password: str = field(repr=False)
    mcp_bearer_token: str = field(repr=False)
    cronometer_account_tz: str | None = None
    cronometer_totp_secret: str | None = field(default=None, repr=False)
    tool_profile: str = "full"
    allowed_tools: frozenset[str] | None = None
    host: str = "0.0.0.0"
    port: int = 8000
    public_url: str | None = None
    allowed_hosts: tuple[str, ...] = ()
    log_level: str = "INFO"


def _parse_csv(raw: str | None) -> list[str]:
    if not raw:
        return []
    return [item.strip() for item in raw.split(",") if item.strip()]


def _dedupe(items: list[str]) -> tuple[str, ...]:
    seen: set[str] = set()
    result: list[str] = []
    for item in items:
        key = item.lower()
        if key not in seen:
            seen.add(key)
            result.append(item)
    return tuple(result)


def load_settings(
    env: Mapping[str, str] | None = None,
    *,
    load_dotenv_file: bool = True,
) -> Settings:
    """Load and validate server settings from environment variables.

    Sensitive values (``MCP_BEARER_TOKEN``, ``CRONOMETER_PASSWORD``, and
    ``CRONOMETER_TOTP_SECRET``) are never included in error messages.
    """
    if env is None:
        if load_dotenv_file:
            dotenv_path = find_dotenv(usecwd=True)
            if dotenv_path:
                load_dotenv(dotenv_path, override=False)
        source: Mapping[str, str] = os.environ
    else:
        source = env

    bearer_token = (source.get("MCP_BEARER_TOKEN") or "").strip()
    if len(bearer_token) < MIN_BEARER_TOKEN_LENGTH:
        raise ConfigurationError(
            f"MCP_BEARER_TOKEN must be set and at least {MIN_BEARER_TOKEN_LENGTH} characters long."
        )

    username = (source.get("CRONOMETER_USERNAME") or "").strip()
    if not username:
        raise ConfigurationError("CRONOMETER_USERNAME must be set.")

    password = source.get("CRONOMETER_PASSWORD") or ""
    if not password:
        raise ConfigurationError("CRONOMETER_PASSWORD must be set.")

    raw_tz = (source.get("CRONOMETER_ACCOUNT_TZ") or "").strip()
    account_tz: str | None = None
    if raw_tz:
        try:
            ZoneInfo(raw_tz)
        except (ZoneInfoNotFoundError, ValueError) as exc:
            raise ConfigurationError(
                f"Invalid CRONOMETER_ACCOUNT_TZ: {raw_tz!r}. "
                "Use an IANA timezone name such as 'Europe/London'."
            ) from exc
        account_tz = raw_tz

    raw_totp = (source.get("CRONOMETER_TOTP_SECRET") or "").strip()
    totp_secret = raw_totp or None

    raw_profile = (source.get("CRONOMETER_MCP_PROFILE") or "full").strip().lower()
    if raw_profile not in VALID_TOOL_PROFILES:
        profiles = ", ".join(sorted(VALID_TOOL_PROFILES))
        raise ConfigurationError(f"CRONOMETER_MCP_PROFILE must be one of: {profiles}.")

    raw_tools = source.get("CRONOMETER_MCP_TOOLS")
    allowed_tools: frozenset[str] | None = None
    if raw_tools is not None and raw_tools.strip():
        parsed_tools = _parse_csv(raw_tools)
        if not parsed_tools:
            raise ConfigurationError(
                "CRONOMETER_MCP_TOOLS must contain at least one tool name when set."
            )
        allowed_tools = frozenset(parsed_tools)

    raw_port = (source.get("PORT") or "8000").strip()
    try:
        port = int(raw_port)
    except ValueError as exc:
        raise ConfigurationError("PORT must be an integer between 1 and 65535.") from exc
    if not 1 <= port <= 65535:
        raise ConfigurationError("PORT must be an integer between 1 and 65535.")

    host = (source.get("HOST") or "0.0.0.0").strip() or "0.0.0.0"

    raw_public_url = (source.get("PUBLIC_URL") or "").strip()
    public_url: str | None = None
    if raw_public_url:
        parsed_url = urlparse(raw_public_url)
        if parsed_url.scheme not in ("http", "https") or not parsed_url.netloc:
            raise ConfigurationError("PUBLIC_URL must be a valid http:// or https:// URL.")
        public_url = raw_public_url

    allowed_hosts = _dedupe(
        _parse_csv(source.get("ALLOWED_HOSTS"))
        + _parse_csv(source.get("FASTMCP_HTTP_ALLOWED_HOSTS"))
    )

    log_level = (source.get("LOG_LEVEL") or "INFO").strip().upper()
    if log_level not in _VALID_LOG_LEVELS:
        allowed_levels = ", ".join(sorted(_VALID_LOG_LEVELS))
        raise ConfigurationError(f"LOG_LEVEL must be one of: {allowed_levels}.")

    return Settings(
        cronometer_username=username,
        cronometer_password=password,
        mcp_bearer_token=bearer_token,
        cronometer_account_tz=account_tz,
        cronometer_totp_secret=totp_secret,
        tool_profile=raw_profile,
        allowed_tools=allowed_tools,
        host=host,
        port=port,
        public_url=public_url,
        allowed_hosts=allowed_hosts,
        log_level=log_level,
    )
