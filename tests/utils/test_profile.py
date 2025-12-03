"""Tests for :mod:`wspy.utils.profile`."""

from __future__ import annotations

import json

import pytest

from wspy.utils.profile import (
    AuthConfig,
    AuthToken,
    AuthTokens,
    Config,
    Connection,
    ConnectionList,
    MAX_AUTH_TOKEN_COUNT,
    ProfileManager,
    TokenName,
)


def test_auth_tokens_from_json_backfills_all_slots() -> None:
    payload = {
        TokenName.TOKEN_1.value: {"value": "abc", "displayName": "Primary"},
    }

    tokens = AuthTokens.from_json(payload)
    serialized = tokens.to_dict()

    assert serialized[TokenName.TOKEN_1.value] == payload[TokenName.TOKEN_1.value]
    assert len(serialized) == MAX_AUTH_TOKEN_COUNT
    for token_name in TokenName:
        assert token_name.value in serialized
        assert serialized[token_name.value]["value"] == payload.get(token_name.value, {}).get("value", "")


def test_connection_list_index_and_lookup() -> None:
    connection = Connection(
        connection_name="analytics",
        connection_string="DSN=meta",
        password="secret",
        user_id="etl",
        auth_tokens=AuthTokens.skeleton(),
        auth_config=AuthConfig.skeleton(),
    )

    connections = ConnectionList()
    key = connections.append(connection)

    assert key == "analytics"
    assert connections.get(key) is connection
    with pytest.raises(KeyError):
        connections.get("missing")


def test_config_round_trip_preserves_connections() -> None:
    connection = Connection(
        connection_name="warehouse",
        connection_string="Driver=Postgres",
        password="hunter2",
        user_id="admin",
        auth_tokens=AuthTokens(
            **{TokenName.TOKEN_2: AuthToken(value="refresh-me", displayName="Secondary")}
        ),
        auth_config=AuthConfig(auth_script_command="python auth.py", auth_expires_after_mins=30),
    )

    connections = ConnectionList()
    connections.append(connection)

    config = Config(
        auth_config=AuthConfig(auth_script_command="auth.sh", auth_expires_after_mins=60),
        auth_tokens=AuthTokens.skeleton(),
        connections=connections,
        red_connection_method="DSN",
        red_connection_string="DSN=meta",
        red_database="metadata",
        red_dsn="meta",
        red_dsn_architecture="x64",
        red_server="meta.local",
        red_server_port="1433",
        red_user_id="meta_user",
        red_user_pwd="password",
    )

    round_trip = Config.from_json(config.to_dict())

    assert round_trip.to_dict() == config.to_dict()


def test_profile_manager_flush_and_refresh(tmp_path) -> None:
    profile_path = tmp_path / "profile.json"
    ProfileManager.empty(profile_path, format_json=True)

    with ProfileManager(profile_path, dry_run=False, format_json=True, sort_keys=True) as manager:
        manager.root.red_server = "meta.example.com"
        manager.root.auth_tokens.update_token(TokenName.TOKEN_3, "xyz", "Automation")
        manager.flush()

        manager.root.red_server = "should-reset"
        manager.refresh()

        assert manager.root.red_server == "meta.example.com"

    persisted = json.loads(profile_path.read_text())

    assert persisted["redServer"] == "meta.example.com"
    assert (
        persisted["authTokens"][TokenName.TOKEN_3.value]["displayName"]
        == "Automation"
    )
