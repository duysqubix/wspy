"""DPAPI and Fernet helpers tailored for WhereScape RED secrets.

Overview
--------

:mod:`wspy.utils.encrypt` exposes a minimal abstraction for encrypting and
decrypting secrets that RED expects in scheduler settings or other stored
credentials. Implementations derive from :class:`BaseEncryptUtility`, with
:class:`DPAPIEncrypt` providing a Windows-only adapter around RED's
``encryption-util.jar`` and :class:`DefaultEncrypt` offering a cross-platform
Fernet-based option for local secrets.

Examples
--------

Inspecting the available actions:

.. doctest::

    >>> from wspy.utils.encrypt import EncryptActionType
    >>> sorted(action.value for action in EncryptActionType)
    ['decrypt', 'encrypt']

Triggering the Windows-only guard:

.. doctest::

    >>> import os
    >>> from wspy.utils.encrypt import DPAPIEncrypt
    >>> if os.name != "nt":
    ...     try:
    ...         DPAPIEncrypt()
    ...     except NotImplementedError as exc:
    ...         print(str(exc))
    DPAPI is only supported on Windows

Using the Fernet-based helper with a password-derived key:

.. doctest::

    >>> from wspy.utils.encrypt import DefaultEncrypt
    >>> enc = DefaultEncrypt(
    ...     signing_token="passphrase",
    ...     token_type="password",
    ...     salt=b"pepper",
    ... )
    >>> enc.decrypt(enc.encrypt(b"doctest-secret"))
    b'doctest-secret'
"""

import base64
import os
import subprocess
import hashlib

from abc import ABC, abstractmethod
from enum import StrEnum
from pathlib import Path
from typing import Literal
from cryptography.fernet import Fernet
from cryptography.hazmat.primitives.kdf.scrypt import Scrypt

from wspy.database.common import is_linux, is_windows
from wspy.utils.log import _internal_log


__all__ = [
    "BaseEncryptUtility",
    "EncryptActionType",
    "InvalidTokenType",
    "DefaultEncrypt",
    "DPAPIEncrypt",
]


def _get_unique_identifer() -> bytes:
    """Return a machine-specific identifier for key derivation.

    On Linux systems the function prefers ``/etc/machine-id`` and falls back to
    ``/var/lib/dbus/machine-id``. On Windows it reads the registry value
    ``SOFTWARE\\Microsoft\\Cryptography:MachineGuid``. The identifier is used as
    an entropy source when no signing token is explicitly provided to
    :class:`DefaultEncrypt`.

    Returns
    -------
    bytes
        UTF-8 encoded, machine-specific identifier suitable for key derivation.

    Raises
    ------
    RuntimeError
        If the identifier cannot be located or the current operating system is
        unsupported.
    """
    try:
        if is_linux():
            for path in (Path("/etc/machine-id"), Path("/var/lib/dbus/machine-id")):
                if path.exists():
                    return path.read_text().strip().encode("utf-8")
            raise Exception("Unable to grab unique identifier on linux host")
        elif is_windows():
            try:  # pragma: no cover - exercised implicitly on Windows
                import winreg  # type: ignore
            except ImportError as exc:  # pragma: no cover - defensive
                raise RuntimeError("winreg module unavailable on this platform") from exc

            key_path = r"SOFTWARE\Microsoft\Cryptography"
            value_name = "MachineGuid"
            try:
                with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, key_path) as key:
                    value, _ = winreg.QueryValueEx(key, value_name)
                    return value.encode("utf-8")
            except Exception as e:
                raise RuntimeError("Unable to grab unique identifier on windows host") from e
        else:
            raise RuntimeError("Unsupported OS")

    except Exception as e:
        raise RuntimeError(e) from e


class EncryptActionType(StrEnum):
    """Enumerate supported encryption utility actions."""

    ENCRYPT = "encrypt"
    DECRYPT = "decrypt"


class InvalidTokenType(Exception): ...


class InvalidTokenLength(Exception): ...


class BaseEncryptUtility(ABC):
    """Define the interface every encryption helper must implement."""

    @abstractmethod
    def encrypt(self, data: bytes | str, encoding="utf-8") -> bytes:
        """Encrypt a plaintext payload and return ciphertext bytes.

        Parameters
        ----------
        data : bytes
            UTF-8 (or similar) encoded plaintext to protect.

        Returns
        -------
        bytes
            Ciphertext produced by the underlying mechanism.
        """

    @abstractmethod
    def decrypt(self, data: bytes) -> bytes:
        """Decrypt ciphertext bytes and return the original plaintext.

        Parameters
        ----------
        data : bytes
            Ciphertext emitted by :meth:`encrypt` or a compatible producer.

        Returns
        -------
        bytes
            Decoded plaintext payload.
        """


SigningTokenType = Literal["raw", "env", "password"]


class DefaultEncrypt(BaseEncryptUtility):
    """Fernet-backed encryptor for RED secrets on non-Windows hosts.

    Parameters
    ----------
    signing_token : bytes | str | None, optional
        Token material used to derive the signing key. When ``None`` a
        machine-identifier-derived key is generated, so ciphertext can only be
        decrypted on the same host.
    token_type : SigningTokenType, optional
        How to interpret ``signing_token``. ``"password"`` derives a key via
        Scrypt, ``"env"`` reads the value from an environment variable, and
        ``"raw"`` treats the supplied bytes as already base64-safe.
    salt : bytes | str | None, optional
        Salt applied when ``token_type`` is ``"password"``. If omitted, an
        empty salt is used for compatibility with existing RED exports.
    encoding : str, optional
        Character encoding applied when string inputs must become bytes.
        Defaults to ``"utf-8"``.

    Notes
    -----
    - Output is always a URL-safe base64 Fernet token.
    - Passing ``signing_token=None`` yields an ephemeral key derived from the
      local machine identifier; encrypted bytes will not decrypt elsewhere.
    - :class:`InvalidTokenType` is raised when ``token_type`` is not ``raw``,
      ``env``, or ``password``.

    Examples
    --------
    Reading the key from an environment variable:

    .. doctest::

        >>> import os
        >>> from wspy import DefaultEncrypt
        >>> os.environ['WS_ENCRYPT_SECRET'] = 'env-secret'
        >>> env_enc = DefaultEncrypt(signing_token='WS_ENCRYPT_SECRET', token_type='env')
        >>> env_enc.decrypt(env_enc.encrypt(b'payload'))
        b'payload'

    Deriving from a password and salt:

    .. doctest::

        >>> pwd_enc = DefaultEncrypt(signing_token='passphrase', token_type='password', salt=b'pepper')
        >>> pwd_enc.decrypt(pwd_enc.encrypt(b'payload'))
        b'payload'

    Treating a raw byte token as the key material:

    .. doctest::

        >>> raw_enc = DefaultEncrypt(signing_token=b'raw-key-bytes', token_type='raw')
        >>> raw_enc.decrypt(raw_enc.encrypt(b'payload'))
        b'payload'
    """

    def __init__(
        self,
        signing_token: bytes | str | None = None,
        token_type: SigningTokenType = "password",
        salt: bytes | str | None = None,
        encoding="utf-8",
    ):
        self.token_type = token_type
        self.salt = salt
        self.encoding = encoding
        self.token: bytes = self._derive_signing_key(
            signing_token=signing_token, token_type=token_type, salt=salt, encoding=encoding
        )

        # 256-hash to ensure 32-byte length
        # self.token = hashlib.sha256(self.token).digest()

        self._fernet = Fernet(self.token)

    def _derive_key_from_password(self, signing_token: bytes, salt: bytes | None = None):
        """Derive 32 bytes of key material from password input.

        Parameters
        ----------
        signing_token : bytes
            Password-like material used as input to the Scrypt key derivation
            function.
        salt : bytes | None, optional
            Optional salt. When omitted, an empty salt is used to remain
            compatible with existing RED exports.

        Returns
        -------
        bytes
            32-byte digest that will be hashed and base64-encoded before
            constructing :class:`Fernet`.
        """
        if not salt:
            salt = b""

        kdf = Scrypt(salt=salt, length=32, n=2**14, r=8, p=1)
        key = kdf.derive(signing_token)
        return hashlib.sha256(key).digest()

    def _derive_signing_key(
        self,
        signing_token: bytes | str | None = None,
        token_type: SigningTokenType = "raw",
        salt: bytes | str | None = None,
        encoding="utf-8",
    ) -> bytes:
        """Resolve a signing key based on token source and type.

        Parameters
        ----------
        signing_token : bytes | str | None, optional
            Raw token bytes, a string reference, or ``None`` to trigger
            machine-identifier derivation.
        token_type : SigningTokenType, optional
            Interpretation strategy: ``"raw"`` treats ``signing_token`` as key
            bytes (then hashes them), ``"env"`` reads an environment variable,
            and ``"password"`` derives a key via Scrypt.
        salt : bytes | str | None, optional
            Salt used with the ``"password"`` strategy.
        encoding : str, optional
            Encoding used when converting string inputs to bytes.

        Returns
        -------
        bytes
            URL-safe base64 encoded signing key derived from SHA-256 hashed
            input material.

        Raises
        ------
        InvalidTokenType
            When ``token_type`` is not recognised.
        KeyError
            When ``token_type`` is ``"env"`` and the referenced environment
            variable is missing.
        """
        if not signing_token:
            return self._derive_key_from_password(
                signing_token=_get_unique_identifer(),
                salt=None,
            )

        # force to str first
        if isinstance(signing_token, str):
            signing_token = bytes(signing_token, encoding=encoding)

        if isinstance(salt, str):
            salt = bytes(salt, encoding=encoding)

        match token_type.lower():
            case "raw":
                key = signing_token

            case "env":
                key = os.environ[str(signing_token, encoding=encoding)].encode(encoding)

            case "password":
                key = self._derive_key_from_password(
                    signing_token,
                    salt=salt,
                )

            case _:
                raise InvalidTokenType(f"Invalid token type: {token_type}")

        hashed = hashlib.sha256(key).digest()
        return base64.urlsafe_b64encode(hashed)

    def encrypt(self, data: bytes) -> bytes:
        """Encrypt plaintext bytes using the derived Fernet key.

        Parameters
        ----------
        data : bytes
            Plaintext payload to protect.

        Returns
        -------
        bytes
            URL-safe base64 encoded ciphertext.
        """
        return self._fernet.encrypt(data)

    def decrypt(self, data: bytes) -> bytes:
        """Decrypt Fernet ciphertext previously produced by :meth:`encrypt`.

        Parameters
        ----------
        data : bytes
            Ciphertext emitted by :meth:`encrypt` or compatible Fernet
            producer.

        Returns
        -------
        bytes
            Original plaintext payload.
        """
        return self._fernet.decrypt(data)


class DPAPIEncrypt(BaseEncryptUtility):
    """DPAPI-based encryption utility for Windows systems only.

    Parameters
    ----------
    red_install_dir : str | Path, optional
        WhereScape RED installation directory that contains ``jre`` and the
        ``Standalone/encryption-util.jar`` helper. Defaults to the standard
        ``C:\\Program Files\\Wherescape\\RED`` path.

    .. warning::

        This helper requires Windows. Instantiating on other platforms raises
        :class:`NotImplementedError` immediately to avoid confusing fallbacks.
    """

    def __init__(
        self,
        red_install_dir: str | Path = r"C:\Program Files\Wherescape\RED",
    ) -> None:
        if os.name != "nt":
            msg = "DPAPI is only supported on Windows"
            raise NotImplementedError(msg)
        self.red_install_dir = red_install_dir
        self.jre = Path(red_install_dir) / "jre" / "bin" / "java.exe"
        self.jar = Path(red_install_dir) / "Standalone" / "encryption-util.jar"

        if not self.jre.exists():
            msg = f"Java Runtime Environment not found at {self.jre}"
            _internal_log("ERROR", msg)
            raise FileNotFoundError(msg)
        if not self.jar.exists():
            msg = f"RED encryption utility not found at {self.jar}"
            _internal_log("ERROR", msg)
            raise FileNotFoundError(msg)

    def _run_encryption_tool(
        self,
        action: EncryptActionType,
        data: str,
    ) -> subprocess.CompletedProcess[str] | None:
        """Invoke RED's Java encryption utility with the requested action.

        Parameters
        ----------
        action : EncryptActionType
            ``EncryptActionType.ENCRYPT`` or ``EncryptActionType.DECRYPT``.
        data : str
            Already decoded payload to submit to the Java command.

        Returns
        -------
        subprocess.CompletedProcess[str] | None
            Process result with stdout/stderr captured when the invocation
            succeeds.

        Raises
        ------
        subprocess.CalledProcessError
            Propagated when the Java call exits with a non-zero status.
        """
        encryption_type = "--encryption-type=DPAPI"
        if action == EncryptActionType.DECRYPT:
            encryption_type = "--decryption-type=DPAPI"

        string_to_be_encrypted = "--string-to-be-encrypted=" + data
        if action == EncryptActionType.DECRYPT:
            string_to_be_encrypted = "--string-to-be-decrypted=" + data

        cmd = [
            self.jre,
            "-jar",
            self.jar,
            action.value,
            encryption_type,
            string_to_be_encrypted,
        ]
        try:
            return subprocess.run(cmd, capture_output=True, text=True, check=True)
        except subprocess.CalledProcessError as e:
            msg = f"Failed to run Java command: {e.stderr}"
            _internal_log("ERROR", msg)
            raise e

    def encrypt(self, data: bytes, encoding: str = "utf-8") -> bytes:
        """Encrypt plaintext bytes using the RED DPAPI Java helper.

        Parameters
        ----------
        data : bytes
            Bytes-like payload (commonly UTF-8 encoded strings).
        encoding : str, optional
            Text encoding used to decode the plaintext and encode the response.
            Defaults to ``"utf-8"``.

        Returns
        -------
        bytes
            Ciphertext emitted by the Java utility, stripped of whitespace.
        """
        result = self._run_encryption_tool(
            EncryptActionType.ENCRYPT,
            data.decode(encoding).strip(),
        )
        return result.stdout.encode(encoding).strip()

    def decrypt(self, data: bytes, encoding: str = "utf-8") -> bytes:
        """Decrypt ciphertext bytes using the RED DPAPI Java helper.

        Parameters
        ----------
        data : bytes
            DPAPI ciphertext previously generated by RED tooling.
        encoding : str, optional
            Encoding used to decode the ciphertext prior to submission and
            encode the plaintext response. Defaults to ``"utf-8"``.

        Returns
        -------
        bytes
            Recovered plaintext with surrounding whitespace removed.
        """
        result = self._run_encryption_tool(
            EncryptActionType.DECRYPT,
            data.decode(encoding).strip(),
        )
        return result.stdout.encode(encoding).strip()
