r"""Authentication utilities for connecting to RED Meta Repositories.

Overview
--------

The :mod:`wspy.database.auth` module centralizes WhereScape-friendly auth
helpers. Each helper encapsulates a distinct strategy—browser-based OAuth,
client secrets, native tokens—so downstream code can import a stable API. The
current implementation focuses on Azure Entra interactive flows via MSAL.

Examples
--------

Round-tripping cache payloads:

.. doctest::

    >>> from wspy.database.auth import PersistedTokenCache
    >>> cache = PersistedTokenCache()
    >>> encoded = cache._compress_and_encode('{"token": "abc"}')
    >>> cache._decode_and_decompress(encoded)
    '{"token": "abc"}'
"""

############################################################################################################
import base64
import datetime
import json
import lzma
import tempfile
from pathlib import Path

import msal
from azure.core import credentials
from azure.identity import InteractiveBrowserCredential

from wspy.utils.encrypt import BaseEncryptUtility
from wspy.utils.log import _internal_log

__all__ = [
    "PersistedTokenCache",
    "InteractiveEntraOAuth2",
]


class PersistedTokenCache(msal.SerializableTokenCache):
    """Serializable token cache that compresses and base64-encodes payloads.

    The default MSAL cache can grow quickly. Compressing the JSON before
    writing it to disk keeps profile artifacts smaller, and base64 encoding
    produces text that travels cleanly across filesystems.
    """

    def _compress_and_encode(self, state: str) -> bytes:
        """Compress and base64 encode the serialized cache state.

        Parameters
        ----------
        state : str
            Raw JSON payload returned by :class:`msal.SerializableTokenCache`.

        Returns
        -------
        bytes
            Base64 text containing the compressed cache.

        Examples
        --------

        .. doctest::

            >>> from wspy.database.auth import PersistedTokenCache
            >>> cache = PersistedTokenCache()
            >>> isinstance(cache._compress_and_encode("{}"), bytes)
            True
        """
        state_bytes = state.encode("utf-8")
        state_bytes = lzma.compress(state_bytes)
        compressed_bytes = state_bytes
        encoded_bytes = base64.b64encode(compressed_bytes)
        return encoded_bytes

    def _decode_and_decompress(self, encoded_bytes: bytes) -> str:
        """Decode and decompress a base64-encoded cache record.

        Parameters
        ----------
        encoded_bytes : bytes
            Base64 payload produced by :meth:`_compress_and_encode`.

        Returns
        -------
        str
            Original JSON cache string.
        """
        compressed_bytes = base64.b64decode(encoded_bytes)
        compressed_bytes = lzma.decompress(compressed_bytes)
        decompressed_bytes = compressed_bytes
        return decompressed_bytes.decode("utf-8")

    def serialize(self) -> str:
        """Return a compressed JSON representation of the cache state.

        Returns
        -------
        str
            Compressed JSON text suitable for persistence.
        """
        return self._compress_and_encode(super().serialize()).decode("utf-8")
        # return super().serialize()

    def deserialize(self, state: str) -> None:
        """Restore cache state from a compressed JSON payload.

        Parameters
        ----------
        state : str
            Compressed JSON produced by :meth:`serialize`.
        """
        super().deserialize(self._decode_and_decompress(state))
        # super().deserialize(state)


class InteractiveEntraOAuth2:
    """Manage Entra ID OAuth2 tokens backed by a persisted MSAL cache.

    Parameters
    ----------
    scopes : str
        Space-delimited scopes requested from Entra ID pipelines.
    token_cache_file : Path, optional
        Location of the serialized MSAL cache on disk. Defaults to a temp-file
        path (``<temp>/.ws-entra-token-cache.bin``).
    encrypt_cls : type[BaseEncryptUtility] | None, optional
        Optional :class:`~wspy.utils.encrypt.BaseEncryptUtility` class used to
        encrypt the cache before persisting it to disk.
    """

    def __init__(
        self,
        scopes: str,
        token_cache_file: Path = (Path(tempfile.gettempdir()) / ".ws-entra-token-cache.bin"),
        encrypt_cls: type[BaseEncryptUtility] | None = None,
    ):
        """Initialize the authentication helper.

        Parameters
        ----------
        scopes : str
            Space-delimited scopes requested from Entra ID.
        token_cache_file : Path, optional
            Location of the serialized MSAL cache on disk.
        encrypt_cls : type[BaseEncryptUtility] | None, optional
            Helper used to encrypt/decrypt the cache payload before it is
            written to disk.

        Raises
        ------
        Exception
            Propagated when the cache file path cannot be resolved.
        """
        try:
            token_cache_file = Path(token_cache_file)
        except Exception as e:
            _internal_log("ERROR", f"Error converting token cache file to Path: {e}")
            raise e

        self._scopes = scopes
        self._credential = InteractiveBrowserCredential(_cache=PersistedTokenCache())
        self._token_cache_file = token_cache_file
        self._encrypt_cls = encrypt_cls

    def get_token(self, refresh: bool = False, refresh_attempt: int = 0) -> credentials.AccessToken:
        """Acquire an access token, using persisted or interactive MSAL flows.

        This method tries to retrieve an Azure access token for the configured
        scopes. If a token cache file does not exist or if a refresh is
        requested, an interactive browser login is triggered and the resulting
        credentials are persisted to disk (optionally encrypted). If the cache is
        present, it is deserialized and used for a silent token acquisition; if a
        stored token is invalid or expired, the cache is purged and a new
        interactive login initiated (with a maximum of 2 attempts).

        Token cache persistence:
          - The MSAL token cache is serialized, compressed, base64-encoded, and then optionally encrypted.
          - It is stored on disk in JSON format alongside basic account metadata needed to reconstruct
            the necessary MSAL PublicClientApplication and authorities for silent token retrieval.

        Parameters
        ----------
        refresh : bool, optional
            If ``True``, forces an interactive browser authentication flow,
            ignoring any existing token cache file (default: ``False``).
        refresh_attempt : int, optional
            Internal use only. Tracks recursive refresh attempts to avoid infinite retry loops.

        Returns
        -------
        azure.core.credentials.AccessToken
            The Azure access token for the configured scopes, with an expiration UTC timestamp.

        Raises
        ------
        ValueError
            If no accounts exist in the MSAL cache, or if token retrieval fails after max attempts.
        Exception
            If the token cache cannot be (de)serialized or any file or encryption error occurs.

        Notes
        -----
        - Logging is used at DEBUG/INFO/ERROR levels to capture all cache and credential decisions.
        - If a token cannot be silently acquired from cache, this method auto-removes the cache
          and retries an interactive flow (maximum once).
        - Uses MSAL's `acquire_token_silent_with_error` to surface details if silent acquisition fails.

        Examples
        --------
        .. code-block:: python

            from wspy.database.auth import InteractiveEntraOAuth2
            auth = InteractiveEntraOAuth2(scopes="https://database.windows.net/.default")
            token = auth.get_token()
            print(token.token)  # The raw Bearer token

        """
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
            raw_token = self.app.acquire_token_silent_with_error(
                scopes=[self._scopes],
                account=account,
            )

            if raw_token.get("error", None):
                _internal_log("DEBUG", f"Error acquiring token, attempting to refresh: {raw_token.get('error')}")
                _internal_log("DEBUG", "Removing cached access token file and retrying...")
                self._token_cache_file.unlink(missing_ok=True)

                if refresh_attempt > 1:
                    _internal_log("ERROR", "Max refresh attempts reached, giving up")
                    raise ValueError(f"Error acquiring token: {raw_token.get('error')}")
                return self.get_token(refresh=True, refresh_attempt=refresh_attempt + 1)

            _internal_log("INFO", f"Raw token: {raw_token}")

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
