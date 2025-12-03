"""DPAPI encryption helpers tailored for WhereScape RED profiles.

Overview
--------

:mod:`wspy.utils.encrypt` exposes a minimal abstraction for encrypting and
decrypting secrets that RED expects in scheduler profiles. Implementations
derive from :class:`BaseEncryptUtility`, with :class:`DPAPIEncrypt` providing a
Windows-only adapter around RED's ``encryption-util.jar``.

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
"""

import os
import subprocess
from abc import ABC, abstractmethod
from enum import StrEnum
from pathlib import Path

from wspy.utils.log import _internal_log


class EncryptActionType(StrEnum):
    """Enumerate supported encryption utility actions."""

    ENCRYPT = "encrypt"
    DECRYPT = "decrypt"


class BaseEncryptUtility(ABC):
    """Define the interface every encryption helper must implement."""

    @abstractmethod
    def encrypt(self, data: bytes) -> bytes:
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
