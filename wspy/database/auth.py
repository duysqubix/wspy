############################################################################################################
import msal
import lzma
import base64
import tempfile
from pathlib import Path
import datetime
import json

from wspy.utils.log import _internal_log
from wspy.utils.encrypt import BaseEncryptUtility

from azure.identity import InteractiveBrowserCredential
from azure.core import credentials


class PersistedTokenCache(msal.SerializableTokenCache):
    def _compress_and_encode(self, state: str) -> bytes:
        state_bytes = state.encode("utf-8")
        state_bytes = lzma.compress(state_bytes)
        compressed_bytes = state_bytes
        encoded_bytes = base64.b64encode(compressed_bytes)
        return encoded_bytes

    def _decode_and_decompress(self, encoded_bytes: bytes) -> str:
        compressed_bytes = base64.b64decode(encoded_bytes)
        compressed_bytes = lzma.decompress(compressed_bytes)
        decompressed_bytes = compressed_bytes
        return decompressed_bytes.decode("utf-8")

    def serialize(self) -> str:
        return self._compress_and_encode(super().serialize()).decode("utf-8")
        # return super().serialize()

    def deserialize(self, state: str) -> None:
        super().deserialize(self._decode_and_decompress(state))
        # super().deserialize(state)


class InteractiveEntraOAuth2:
    def __init__(
        self,
        scopes: str,
        token_cache_file: Path = (Path(tempfile.gettempdir()) / ".ws-entra-token-cache.bin"),
        encrypt_cls: type[BaseEncryptUtility] | None = None,
    ):
        try:
            token_cache_file = Path(token_cache_file)
        except Exception as e:
            _internal_log("ERROR", f"Error converting token cache file to Path: {e}")
            raise e

        self._scopes = scopes
        self._credential = InteractiveBrowserCredential(_cache=PersistedTokenCache())
        self._token_cache_file = token_cache_file
        self._encrypt_cls = encrypt_cls

    def get_token(self, refresh: bool = False) -> credentials.AccessToken:
        if not self._token_cache_file.exists() or refresh:
            _internal_log("DEBUG", "No token cache file found, running normal workflow")
            token = self._credential.get_token(self._scopes)
            self.app = self._credential._get_app()

            # assume first entry is the one we are looking for
            act = self.app.get_accounts()
            if not act:
                raise ValueError("No account found")
            act = act[0]
            additional_metadata = {
                "realm": self.app.authority.tenant,
                "environment": self.app.authority.instance,
                "home_account_id": act["home_account_id"],
                "client_id": self.app.client_id,
            }

            data_store = {
                **additional_metadata,
                "token_cache": self.app.token_cache.serialize(),
            }

            with open(self._token_cache_file, "w") as f:
                if self._encrypt_cls:
                    _internal_log("DEBUG", "Encrypting token cache")
                    data_store["token_cache"] = self._encrypt_cls.encrypt(
                        data_store["token_cache"].encode("utf-8")
                    ).decode("utf-8")
                f.write(json.dumps(data_store))

        else:
            _internal_log("DEBUG", f"Token cache file found [{self._token_cache_file}], running silent workflow")
            self.token = None
            token_cache = PersistedTokenCache()
            try:
                _internal_log("DEBUG", "Deserializing token cache")
                with open(self._token_cache_file, "r") as f:
                    ds = json.load(f)

                    token_cache_str = ds["token_cache"]
                    if self._encrypt_cls:
                        _internal_log("DEBUG", "Decrypting token cache")
                        token_cache_str = self._encrypt_cls.decrypt(token_cache_str.encode("utf-8")).decode("utf-8")

                    token_cache.deserialize(token_cache_str)
            except Exception as e:
                _internal_log("ERROR", f"Error deserializing token cache: {e}")
                raise e
            scopes_flattened = self._scopes + " https://ossrdbms-aad.database.windows.net/user_impersonation"
            refresh_key = (
                f"{ds['home_account_id']}-{ds['environment']}-refreshtoken-{ds['client_id']}--{scopes_flattened}"
            )
            account_key = f"{ds['home_account_id']}-{ds['environment']}-organizations"

            tenant_id = ds["home_account_id"].split(".")[1]
            client_id = token_cache._cache["RefreshToken"][refresh_key]["client_id"]
            environment = token_cache._cache["RefreshToken"][refresh_key]["environment"]
            authority = f"https://{environment}/{tenant_id}"

            username = token_cache._cache["Account"][account_key]["username"]
            self.app = msal.PublicClientApplication(
                client_id=client_id,
                authority=authority,
                token_cache=token_cache,
            )

            account = self.app.get_accounts(username=username)[0]
            raw_token = self.app.acquire_token_silent(
                scopes=[self._scopes],
                account=account,
            )

            expires_in = raw_token["expires_in"]
            expires_on = datetime.datetime.now() + datetime.timedelta(seconds=expires_in)
            expires_on = expires_on.timestamp()
            token = credentials.AccessToken(
                token=raw_token["access_token"],
                expires_on=expires_on,
            )
        _internal_log("INFO", "Token acquired")
        expires_utc = datetime.datetime.fromtimestamp(token.expires_on, tz=datetime.timezone.utc).strftime(
            "%Y-%m-%d %H:%M:%S UTC"
        )
        _internal_log("INFO", f"Token expires on (UTC): {expires_utc}")
        return token


##############################################################################
