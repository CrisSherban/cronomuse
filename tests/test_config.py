"""Configuration and fail-fast startup validation tests."""

from __future__ import annotations

import secrets

import pytest

from cronomuse.config import ConfigurationError, load_settings
from cronomuse.server import build_mcp_server, main


def _base_env(**overrides: str) -> dict[str, str]:
    env = {
        "CRONOMETER_USERNAME": "test-user@example.invalid",
        "CRONOMETER_PASSWORD": "non-real-test-password",
        "MCP_BEARER_TOKEN": secrets.token_hex(24),
    }
    env.update(overrides)
    return env


@pytest.mark.parametrize(
    "bad_token",
    [
        "",
        "   ",
        "a" * 23,
        "short-token",
    ],
)
def test_bearer_token_missing_or_too_short_fails_without_leaking_value(bad_token: str) -> None:
    env = _base_env(MCP_BEARER_TOKEN=bad_token)
    with pytest.raises(ConfigurationError) as exc_info:
        load_settings(env, load_dotenv_file=False)
    message = str(exc_info.value)
    assert "MCP_BEARER_TOKEN" in message
    if bad_token.strip():
        assert bad_token.strip() not in message


def test_bearer_token_exact_minimum_and_longer_succeed() -> None:
    for length in (24, 64):
        token = "t" * length
        settings = load_settings(_base_env(MCP_BEARER_TOKEN=token), load_dotenv_file=False)
        assert len(settings.mcp_bearer_token) == length


def test_settings_repr_redacts_secrets() -> None:
    token = secrets.token_hex(24)
    password = secrets.token_hex(12)
    totp = "JBSWY3DPEHPK3PXP"
    settings = load_settings(
        _base_env(
            MCP_BEARER_TOKEN=token,
            CRONOMETER_PASSWORD=password,
            CRONOMETER_TOTP_SECRET=totp,
        ),
        load_dotenv_file=False,
    )
    rendered = repr(settings)
    assert token not in rendered
    assert password not in rendered
    assert totp not in rendered


@pytest.mark.parametrize("missing_key", ["CRONOMETER_USERNAME", "CRONOMETER_PASSWORD"])
def test_missing_cronometer_credentials_fail(missing_key: str) -> None:
    env = _base_env()
    del env[missing_key]
    with pytest.raises(ConfigurationError, match=missing_key):
        load_settings(env, load_dotenv_file=False)


def test_timezone_validation() -> None:
    ok = load_settings(_base_env(CRONOMETER_ACCOUNT_TZ="Europe/London"), load_dotenv_file=False)
    assert ok.cronometer_account_tz == "Europe/London"

    with pytest.raises(ConfigurationError, match="CRONOMETER_ACCOUNT_TZ"):
        load_settings(_base_env(CRONOMETER_ACCOUNT_TZ="Mars/Olympus"), load_dotenv_file=False)


@pytest.mark.parametrize("bad_port", ["abc", "0", "70000", "-1"])
def test_invalid_port_fails(bad_port: str) -> None:
    with pytest.raises(ConfigurationError, match="PORT"):
        load_settings(_base_env(PORT=bad_port), load_dotenv_file=False)


def test_public_url_and_allowed_hosts_validation() -> None:
    settings = load_settings(
        _base_env(
            PUBLIC_URL="https://crono.example.com",
            ALLOWED_HOSTS="crono.example.com, proxy.example.com",
            FASTMCP_HTTP_ALLOWED_HOSTS="PROXY.example.com, edge.example.com",
        ),
        load_dotenv_file=False,
    )
    assert settings.public_url == "https://crono.example.com"
    assert settings.allowed_hosts == (
        "crono.example.com",
        "proxy.example.com",
        "edge.example.com",
    )

    with pytest.raises(ConfigurationError, match="PUBLIC_URL"):
        load_settings(_base_env(PUBLIC_URL="not-a-url"), load_dotenv_file=False)


def test_tool_allowlist_validation() -> None:
    with pytest.raises(ConfigurationError, match="CRONOMETER_MCP_TOOLS"):
        load_settings(_base_env(CRONOMETER_MCP_TOOLS=" , , "), load_dotenv_file=False)

    with pytest.raises(ConfigurationError, match="not_a_real_tool"):
        build_mcp_server(frozenset({"get_food_log", "not_a_real_tool"}))


@pytest.mark.parametrize("profile", ["full", "core", "safe", "read-only", "CORE"])
def test_tool_profile_validation_valid(profile: str) -> None:
    settings = load_settings(_base_env(CRONOMETER_MCP_PROFILE=profile), load_dotenv_file=False)
    assert settings.tool_profile == profile.lower()


def test_tool_profile_validation_invalid() -> None:
    with pytest.raises(ConfigurationError, match="CRONOMETER_MCP_PROFILE"):
        load_settings(_base_env(CRONOMETER_MCP_PROFILE="minimal"), load_dotenv_file=False)

    with pytest.raises(ConfigurationError, match="CRONOMETER_MCP_PROFILE"):
        build_mcp_server(tool_profile="invalid-profile")


def test_invalid_log_level_fails() -> None:
    with pytest.raises(ConfigurationError, match="LOG_LEVEL"):
        load_settings(_base_env(LOG_LEVEL="VERBOSE"), load_dotenv_file=False)


def test_main_exits_cleanly_on_bad_token(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    short_token = "short-secret-value"
    monkeypatch.setenv("CRONOMETER_USERNAME", "test-user@example.invalid")
    monkeypatch.setenv("CRONOMETER_PASSWORD", "non-real-test-password")
    monkeypatch.setenv("MCP_BEARER_TOKEN", short_token)
    monkeypatch.setattr("cronomuse.config.find_dotenv", lambda **_kwargs: "")

    with pytest.raises(SystemExit) as exc_info:
        main()

    assert exc_info.value.code == 1
    captured = capsys.readouterr()
    assert "Configuration error:" in captured.err
    assert "MCP_BEARER_TOKEN" in captured.err
    assert short_token not in captured.err
    assert short_token not in captured.out
