from wspy.utils.profile import (
    ProfileManager,
    Config,
    Connection,
    AuthTokens,
    AuthToken,
    AuthConfig,
    TokenName,
    MAX_AUTH_TOKEN_COUNT,
)


def test_empty(pm: ProfileManager):
    got = pm.root.to_dict()
    want = Config.skeleton().to_dict()
    assert want == got


def test_create_connection(pm: ProfileManager):
    want = {
        "connectionName": "test_connection",
        "connectionString": "test_connection_string",
        "databaseType": "test_database_type",
        "dsn": "test_dsn",
        "password": "test_password",
        "userId": "test_user_id",
        "authTokens": {},
        "authConfig": {
            "authScriptCommand": "echo 'test_auth_script_command'",
            "authExpiresAfterMins": 10,
        },
    }

    # add remaining empty tokens slots
    for i in range(1, MAX_AUTH_TOKEN_COUNT + 1):
        token_name = TokenName(f"token_{i}")
        if token_name.value not in want["authTokens"]:
            want["authTokens"][token_name.value] = {
                "value": "",
                "displayName": "",
            }

    conn = Connection(
        connection_name=want["connectionName"],
        connection_string=want["connectionString"],
        database_type=want["databaseType"],
        dsn=want["dsn"],
        password=want["password"],
        user_id=want["userId"],
        auth_tokens=AuthTokens(
            **{
                TokenName.TOKEN_1: AuthToken(
                    value=want["authTokens"]["token_1"]["value"],
                    displayName=want["authTokens"]["token_1"]["displayName"],
                )
            },
        ),
        auth_config=AuthConfig(
            auth_script_command=want["authConfig"]["authScriptCommand"],
            auth_expires_after_mins=want["authConfig"]["authExpiresAfterMins"],
        ),
    )
    key = pm.root.connections.append(conn)

    # force write to file
    pm.flush()
    # force read from file
    pm.refresh()

    got = pm.root.connections.get(key).to_dict()
    assert want == got
